from flask import Flask, render_template, request, flash, redirect, url_for, make_response
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, logout_user, login_required, current_user, UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import csv
import os
import io

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-this'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# ---------- User Model ----------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

with app.app_context():
    db.create_all()

# ---------- CSV Helpers ----------
def init_csv():
    if not os.path.exists('data'):
        os.makedirs('data')
    if not os.path.exists('data/fees.csv'):
        with open('data/fees.csv', 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['id', 'timestamp', 'username', 'semester', 'tuition', 'hostel', 'feeding', 'transport', 'total'])
init_csv()

def get_next_id():
    try:
        with open('data/fees.csv', 'r') as f:
            reader = csv.DictReader(f)
            ids = [int(row['id']) for row in reader if row.get('id', '').isdigit()]
            return max(ids) + 1 if ids else 1
    except:
        return 1

# ---------- Routes ----------
@app.route('/')
def index():
    recent_records = []
    try:
        with open('data/fees.csv', 'r') as f:
            reader = csv.DictReader(f)
            all_records = [row for row in reader if row.get('total')]  # skip rows without total
            recent_records = all_records[-5:][::-1]  # last 5, newest first
    except Exception as e:
        print("Error reading CSV for recent:", e)
    return render_template('index.html', recent_records=recent_records)

@app.route('/calculate', methods=['POST'])
def calculate():
    tuition = float(request.form['tuition'])
    hostel = float(request.form['hostel'])
    feeding = float(request.form['feeding'])
    transport = float(request.form['transport'])
    semester = request.form.get('semester', 'General')
    total = tuition + hostel + feeding + transport

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    username = current_user.username if current_user.is_authenticated else 'anonymous'
    next_id = get_next_id()

    with open('data/fees.csv', 'a', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([next_id, timestamp, username, semester, tuition, hostel, feeding, transport, total])

    flash('Record saved!', 'success')
    return render_template('index.html', total=total, saved=True, recent_records=[])

@app.route('/dashboard')
@login_required
def dashboard():
    filter_sem = request.args.get('semester')
    records = []
    semesters = set()
    try:
        with open('data/fees.csv', 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get('username') != current_user.username:
                    continue
                semesters.add(row.get('semester', 'General'))
                if filter_sem and row.get('semester') != filter_sem:
                    continue
                records.append(row)
    except FileNotFoundError:
        pass
    records.sort(key=lambda x: x['timestamp'], reverse=True)
    return render_template('dashboard.html', records=records, semesters=sorted(semesters), current_filter=filter_sem)

@app.route('/analysis')
def analysis():
    totals, tuition_vals, hostel_vals, feeding_vals, transport_vals = [], [], [], [], []
    try:
        with open('data/fees.csv', 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if current_user.is_authenticated and row.get('username') != current_user.username:
                    continue
                try:
                    totals.append(float(row['total']))
                    tuition_vals.append(float(row['tuition']))
                    hostel_vals.append(float(row['hostel']))
                    feeding_vals.append(float(row['feeding']))
                    transport_vals.append(float(row['transport']))
                except:
                    continue
    except:
        pass

    count = len(totals)
    if count > 0:
        avg_total = sum(totals) / count
        max_total = max(totals)
        min_total = min(totals)
        avg_tuition = sum(tuition_vals) / count
        avg_hostel = sum(hostel_vals) / count
        avg_feeding = sum(feeding_vals) / count
        avg_transport = sum(transport_vals) / count
    else:
        avg_total = max_total = min_total = avg_tuition = avg_hostel = avg_feeding = avg_transport = 0

    return render_template('analysis.html',
        count=count, avg=avg_total, max=max_total, min=min_total,
        avg_tuition=avg_tuition, avg_hostel=avg_hostel,
        avg_feeding=avg_feeding, avg_transport=avg_transport)

@app.route('/edit/<int:record_id>', methods=['GET', 'POST'])
@login_required
def edit_record(record_id):
    records = []
    try:
        with open('data/fees.csv', 'r') as f:
            reader = csv.DictReader(f)
            records = list(reader)
    except:
        flash('Data error', 'danger')
        return redirect(url_for('dashboard'))

    idx = None
    for i, r in enumerate(records):
        if int(r['id']) == record_id and r['username'] == current_user.username:
            idx = i
            break
    if idx is None:
        flash('Record not found', 'danger')
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        records[idx]['tuition'] = request.form['tuition']
        records[idx]['hostel'] = request.form['hostel']
        records[idx]['feeding'] = request.form['feeding']
        records[idx]['transport'] = request.form['transport']
        records[idx]['semester'] = request.form['semester']
        records[idx]['total'] = float(request.form['tuition']) + float(request.form['hostel']) + float(request.form['feeding']) + float(request.form['transport'])
        records[idx]['timestamp'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with open('data/fees.csv', 'w', newline='') as f:
            fieldnames = ['id', 'timestamp', 'username', 'semester', 'tuition', 'hostel', 'feeding', 'transport', 'total']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(records)
        flash('Updated', 'success')
        return redirect(url_for('dashboard'))

    return render_template('edit_record.html', record=records[idx])

@app.route('/delete/<int:record_id>')
@login_required
def delete_record(record_id):
    records = []
    try:
        with open('data/fees.csv', 'r') as f:
            reader = csv.DictReader(f)
            records = list(reader)
    except:
        flash('Data error', 'danger')
        return redirect(url_for('dashboard'))

    new_records = [r for r in records if not (int(r['id']) == record_id and r['username'] == current_user.username)]
    if len(new_records) == len(records):
        flash('Permission denied', 'danger')
    else:
        with open('data/fees.csv', 'w', newline='') as f:
            fieldnames = ['id', 'timestamp', 'username', 'semester', 'tuition', 'hostel', 'feeding', 'transport', 'total']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(new_records)
        flash('Deleted', 'success')
    return redirect(url_for('dashboard'))

@app.route('/export')
@login_required
def export_records():
    records = []
    try:
        with open('data/fees.csv', 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row['username'] == current_user.username:
                    records.append(row)
    except:
        pass
    if not records:
        flash('No records', 'warning')
        return redirect(url_for('dashboard'))

    output = io.StringIO()
    fieldnames = ['id', 'timestamp', 'semester', 'tuition', 'hostel', 'feeding', 'transport', 'total']
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for r in records:
        writer.writerow({k: r[k] for k in fieldnames})

    response = make_response(output.getvalue())
    response.headers['Content-Disposition'] = f'attachment; filename={current_user.username}_fees.csv'
    response.headers['Content-type'] = 'text/csv'
    return response

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        if User.query.filter_by(username=username).first():
            flash('Username taken', 'danger')
        elif User.query.filter_by(email=email).first():
            flash('Email registered', 'danger')
        else:
            user = User(username=username, email=email, password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            flash('Account created! Please login.', 'success')
            return redirect(url_for('login'))
        return redirect(url_for('signup'))
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form['username']).first()
        if user and check_password_hash(user.password_hash, request.form['password']):
            login_user(user)
            flash('Logged in', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid credentials', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out', 'info')
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)