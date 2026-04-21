import os
import sys

basedir = os.path.abspath(os.path.dirname(__file__))
sys.path.insert(0, basedir)

print('='*50)
print('Test: Database and Login')
print('='*50)

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'train-ticket-secret-key-2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'train_ticket.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=True)
    password = db.Column(db.String(120), nullable=False)
    real_name = db.Column(db.String(80), nullable=False)
    id_card = db.Column(db.String(18), unique=True, nullable=False)
    phone = db.Column(db.String(11), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method='pbkdf2:sha256')

    def check_password(self, password):
        if self.password_hash:
            return check_password_hash(self.password_hash, password)
        return self.password == password


print('\n[Step 1] Testing password hash function...')
test_pw = 'admin123'
hashed = generate_password_hash(test_pw, method='pbkdf2:sha256')
print(f'  Original password: {test_pw}')
print(f'  Hash starts with: {hashed[:40]}...')
verify_result = check_password_hash(hashed, test_pw)
print(f'  Verify correct password: {verify_result}')
print(f'  Verify wrong password: {check_password_hash(hashed, "wrongpassword")}')


print('\n[Step 2] Connecting to database...')
with app.app_context():
    try:
        users = User.query.all()
        print(f'  Database connected. Number of users: {len(users)}')
        
        for user in users:
            print(f'\n--- User: {user.username} ---')
            print(f'  password_hash exists: {user.password_hash is not None}')
            if user.password_hash:
                print(f'  password_hash (first 40 chars): {user.password_hash[:40]}...')
            else:
                print(f'  password_hash: None')
            
            print(f'  password field: {user.password}')
            
            test_passwords = ['admin123', 'wrongpassword']
            for pw in test_passwords:
                result = user.check_password(pw)
                print(f'  check_password("{pw}"): {result}')
        
        print('\n[Step 3] Testing login logic with admin user...')
        admin = User.query.filter_by(username='admin').first()
        if admin:
            print(f'  Admin user found: {admin.username}')
            
            login_test_password = 'admin123'
            if admin.check_password(login_test_password):
                print(f'  LOGIN SUCCESS: Password "{login_test_password}" is correct!')
            else:
                print(f'  LOGIN FAILED: Password "{login_test_password}" is wrong!')
                
                if admin.password_hash is None:
                    print(f'  WARNING: password_hash is None')
                    print(f'  Trying to set password hash from password field...')
                    
                    if admin.password:
                        print(f'  password field has value, setting password_hash...')
                        admin.set_password(admin.password)
                        db.session.commit()
                        print(f'  Password hash set. Trying again...')
                        
                        admin = User.query.filter_by(username='admin').first()
                        if admin.check_password(login_test_password):
                            print(f'  LOGIN SUCCESS after setting hash!')
                        else:
                            print(f'  Still failed. password field: {admin.password}')
                    else:
                        print(f'  password field is empty')
                        print(f'  Creating new password hash for admin...')
                        admin.set_password('admin123')
                        db.session.commit()
                        print(f'  Password hash created.')
        else:
            print('  Admin user not found!')
        
    except Exception as e:
        print(f'  Error: {e}')
        import traceback
        traceback.print_exc()


print('\n' + '='*50)
print('Test completed!')
print('='*50)
