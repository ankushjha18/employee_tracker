import os
from datetime import datetime, date

from flask import Flask, render_template, redirect, url_for, request, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash


db = SQLAlchemy()
login_manager = LoginManager()


def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key')
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///performance_tracker.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'login'

    with app.app_context():
        db.create_all()

    register_routes(app)
    return app


class Employee(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_code = db.Column(db.String(32), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(16), nullable=False, default='employee')  # 'employee' | 'admin'
    password_hash = db.Column(db.String(255), nullable=False)
    is_active_flag = db.Column(db.Boolean, default=True)

    attendances = db.relationship('Attendance', backref='employee', lazy=True)
    productions = db.relationship('ProductionRecord', backref='employee', lazy=True)

    def get_id(self):
        return f"{self.id}"


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)
    date = db.Column(db.Date, nullable=False, default=date.today)
    status = db.Column(db.String(16), nullable=False, default='present')  # 'present' | 'absent'


class ProductionRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)
    date = db.Column(db.Date, nullable=False, default=date.today)
    quantity = db.Column(db.Integer, nullable=False, default=0)


@login_manager.user_loader
def load_user(user_id):
    return Employee.query.get(int(user_id))


def require_admin():
    return current_user.is_authenticated and current_user.role == 'admin'


def register_routes(app: Flask):
    @app.route('/')
    def index():
        if current_user.is_authenticated:
            if current_user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('employee_home'))
        return redirect(url_for('login'))

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            code = request.form.get('employee_code', '').strip()
            password = request.form.get('password', '')
            user = Employee.query.filter_by(employee_code=code, is_active_flag=True).first()
            if user and check_password_hash(user.password_hash, password):
                login_user(user)
                flash('Logged in successfully.', 'success')
                return redirect(url_for('index'))
            flash('Invalid credentials or inactive account.', 'danger')
        return render_template('login.html')

    @app.route('/logout')
    @login_required
    def logout():
        logout_user()
        return redirect(url_for('login'))

    # Employee views
    @app.route('/employee')
    @login_required
    def employee_home():
        if current_user.role != 'employee':
            return redirect(url_for('admin_dashboard'))
        today = date.today()
        today_attendance = Attendance.query.filter_by(employee_id=current_user.id, date=today).first()
        today_production = ProductionRecord.query.filter_by(employee_id=current_user.id, date=today).first()
        total_qty = db.session.query(db.func.sum(ProductionRecord.quantity)).filter_by(employee_id=current_user.id).scalar() or 0
        return render_template('employee_dashboard.html', today_attendance=today_attendance, today_production=today_production, total_qty=total_qty)

    @app.route('/employee/attendance', methods=['POST'])
    @login_required
    def mark_attendance():
        if current_user.role != 'employee':
            flash('Only employees can mark attendance.', 'warning')
            return redirect(url_for('index'))
        today = date.today()
        existing = Attendance.query.filter_by(employee_id=current_user.id, date=today).first()
        if existing:
            flash('Attendance already marked today.', 'info')
        else:
            att = Attendance(employee_id=current_user.id, date=today, status='present')
            db.session.add(att)
            db.session.commit()
            flash('Attendance marked.', 'success')
        return redirect(url_for('employee_home'))

    @app.route('/employee/production', methods=['POST'])
    @login_required
    def record_production():
        if current_user.role != 'employee':
            flash('Only employees can record production.', 'warning')
            return redirect(url_for('index'))
        try:
            qty = int(request.form.get('quantity', '0'))
        except ValueError:
            qty = 0
        if qty < 0:
            flash('Quantity must be non-negative.', 'danger')
            return redirect(url_for('employee_home'))
        today = date.today()
        record = ProductionRecord.query.filter_by(employee_id=current_user.id, date=today).first()
        if record:
            record.quantity += qty
        else:
            record = ProductionRecord(employee_id=current_user.id, date=today, quantity=qty)
            db.session.add(record)
        db.session.commit()
        flash('Production recorded.', 'success')
        return redirect(url_for('employee_home'))

    # Admin views
    @app.route('/admin')
    @login_required
    def admin_dashboard():
        if not require_admin():
            return redirect(url_for('employee_home'))

        # KPIs
        total_employees = Employee.query.filter_by(role='employee', is_active_flag=True).count()
        today = date.today()
        present_today = Attendance.query.filter_by(date=today, status='present').count()

        # Production totals per employee
        production_totals = (
            db.session.query(Employee.id, Employee.name, db.func.sum(ProductionRecord.quantity).label('total_qty'))
            .outerjoin(ProductionRecord, ProductionRecord.employee_id == Employee.id)
            .filter(Employee.role == 'employee', Employee.is_active_flag == True)
            .group_by(Employee.id)
            .order_by(db.desc('total_qty'))
            .all()
        )
        # Prepare top 3
        top3 = [
            {
                'id': emp_id,
                'name': name,
                'total_qty': int(total_qty or 0),
                'rank': idx + 1,
            }
            for idx, (emp_id, name, total_qty) in enumerate(production_totals[:3])
        ]

        # Chart data: last 14 days total production per day
        last_days = 14
        labels = []
        values = []
        for i in range(last_days - 1, -1, -1):
            day = date.fromordinal(date.today().toordinal() - i)
            labels.append(day.strftime('%d %b'))
            total = (
                db.session.query(db.func.sum(ProductionRecord.quantity))
                .filter(ProductionRecord.date == day)
                .scalar()
            ) or 0
            values.append(int(total))

        return render_template(
            'admin_dashboard.html',
            total_employees=total_employees,
            present_today=present_today,
            production_totals=production_totals,
            top3=top3,
            chart_labels=labels,
            chart_values=values,
        )

    @app.route('/admin/employees')
    @login_required
    def admin_employees():
        if not require_admin():
            return redirect(url_for('index'))
        emps = Employee.query.order_by(Employee.is_active_flag.desc(), Employee.name.asc()).all()
        return render_template('admin_employees.html', employees=emps)

    @app.route('/admin/employees/create', methods=['POST'])
    @login_required
    def admin_create_employee():
        if not require_admin():
            return redirect(url_for('index'))
        name = request.form.get('name', '').strip()
        code = request.form.get('employee_code', '').strip()
        password = request.form.get('password', '').strip()
        if not name or not code or not password:
            flash('Name, code, and password are required.', 'danger')
            return redirect(url_for('admin_employees'))
        if Employee.query.filter_by(employee_code=code).first():
            flash('Employee code already exists.', 'danger')
            return redirect(url_for('admin_employees'))
        emp = Employee(
            name=name,
            employee_code=code,
            role='employee',
            password_hash=generate_password_hash(password),
        )
        db.session.add(emp)
        db.session.commit()
        flash('Employee created.', 'success')
        return redirect(url_for('admin_employees'))

    @app.route('/admin/employees/delete/<int:emp_id>', methods=['POST'])
    @login_required
    def admin_delete_employee(emp_id: int):
        if not require_admin():
            return redirect(url_for('index'))
        if current_user.id == emp_id:
            flash('Cannot delete yourself.', 'warning')
            return redirect(url_for('admin_employees'))
        emp = Employee.query.get_or_404(emp_id)
        emp.is_active_flag = False
        db.session.commit()
        flash('Employee deactivated.', 'success')
        return redirect(url_for('admin_employees'))

    @app.route('/admin/employees/activate/<int:emp_id>', methods=['POST'])
    @login_required
    def admin_activate_employee(emp_id: int):
        if not require_admin():
            return redirect(url_for('index'))
        emp = Employee.query.get_or_404(emp_id)
        emp.is_active_flag = True
        db.session.commit()
        flash('Employee activated.', 'success')
        return redirect(url_for('admin_employees'))

    @app.route('/admin/seed', methods=['POST'])
    @login_required
    def seed_data():
        if not require_admin():
            return redirect(url_for('index'))
        try:
            from faker import Faker
        except Exception:
            flash('Install faker to use seed endpoint.', 'danger')
            return redirect(url_for('admin_dashboard'))
        qty = request.form.get('count', '50').strip()
        try:
            count = max(0, min(1000, int(qty)))
        except ValueError:
            count = 50
        fake = Faker()
        created = 0
        for _ in range(count):
            name = fake.name()
            code = f"EMP{fake.random_int(min=10000, max=99999)}"
            if Employee.query.filter_by(employee_code=code).first():
                continue
            emp = Employee(
                name=name,
                employee_code=code,
                role='employee',
                password_hash=generate_password_hash('password'),
            )
            db.session.add(emp)
            created += 1
        db.session.commit()
        flash(f'Seeded {created} employees (default password: password).', 'success')
        return redirect(url_for('admin_employees'))


def ensure_admin_exists(app: Flask):
    with app.app_context():
        admin_code = os.getenv('ADMIN_CODE', 'ADMIN')
        admin_pass = os.getenv('ADMIN_PASSWORD', 'admin123')
        admin = Employee.query.filter_by(employee_code=admin_code, role='admin').first()
        if not admin:
            admin = Employee(
                name='Administrator',
                employee_code=admin_code,
                role='admin',
                password_hash=generate_password_hash(admin_pass),
            )
            db.session.add(admin)
            db.session.commit()


if __name__ == '__main__':
    app = create_app()
    ensure_admin_exists(app)
    app.run(host='0.0.0.0', port=5000, debug=True)


