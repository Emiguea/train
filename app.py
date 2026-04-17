from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, DateField, SelectField, SubmitField, IntegerField, PasswordField
from wtforms.validators import DataRequired, Length
from datetime import datetime, date
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'train_ticket_secret_key_2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///train_ticket.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    real_name = db.Column(db.String(80), nullable=False)
    id_card = db.Column(db.String(18), unique=True, nullable=False)
    phone = db.Column(db.String(11), nullable=False)
    orders = db.relationship('Order', backref='user', lazy=True)
    
    def __repr__(self):
        return f'<User {self.username}>'


class Train(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    train_no = db.Column(db.String(20), unique=True, nullable=False)
    train_type = db.Column(db.String(20), nullable=False)
    start_station = db.Column(db.String(50), nullable=False)
    end_station = db.Column(db.String(50), nullable=False)
    departure_time = db.Column(db.Time, nullable=False)
    arrival_time = db.Column(db.Time, nullable=False)
    duration = db.Column(db.String(20), nullable=False)
    total_seats = db.Column(db.Integer, nullable=False)
    available_seats = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
    date = db.Column(db.Date, nullable=False)
    orders = db.relationship('Order', backref='train', lazy=True)
    
    def __repr__(self):
        return f'<Train {self.train_no}>'


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_no = db.Column(db.String(30), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    train_id = db.Column(db.Integer, db.ForeignKey('train.id'), nullable=False)
    seat_no = db.Column(db.String(20), nullable=False)
    passenger_name = db.Column(db.String(80), nullable=False)
    passenger_id = db.Column(db.String(18), nullable=False)
    status = db.Column(db.String(20), default='待支付')
    create_time = db.Column(db.DateTime, default=datetime.utcnow)
    total_price = db.Column(db.Float, nullable=False)
    
    def __repr__(self):
        return f'<Order {self.order_no}>'


class SearchForm(FlaskForm):
    start_station = SelectField('出发站', validators=[DataRequired()], choices=[])
    end_station = SelectField('到达站', validators=[DataRequired()], choices=[])
    date = DateField('出发日期', validators=[DataRequired()], default=date.today)
    train_no = StringField('车次号（可选）')
    submit = SubmitField('查询')


class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(min=2, max=80)])
    password = PasswordField('密码', validators=[DataRequired(), Length(min=6, max=120)])
    submit = SubmitField('登录')


class RegisterForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(min=2, max=80)])
    password = PasswordField('密码', validators=[DataRequired(), Length(min=6, max=120)])
    real_name = StringField('真实姓名', validators=[DataRequired(), Length(min=2, max=80)])
    id_card = StringField('身份证号', validators=[DataRequired(), Length(min=18, max=18)])
    phone = StringField('手机号', validators=[DataRequired(), Length(min=11, max=11)])
    submit = SubmitField('注册')


class BookForm(FlaskForm):
    passenger_name = StringField('乘客姓名', validators=[DataRequired()])
    passenger_id = StringField('身份证号', validators=[DataRequired(), Length(min=18, max=18)])
    submit = SubmitField('确认预订')


STATIONS = [
    '北京', '上海', '广州', '深圳', '杭州', '南京', '武汉', '成都',
    '西安', '重庆', '天津', '苏州', '郑州', '长沙', '东莞', '青岛',
    '合肥', '福州', '厦门', '哈尔滨', '沈阳', '大连', '济南', '昆明'
]


def get_stations():
    return [(station, station) for station in STATIONS]


@app.before_request
def before_request():
    if not hasattr(app, 'stations_initialized'):
        app.stations_initialized = True


@app.route('/')
def index():
    form = SearchForm()
    form.start_station.choices = get_stations()
    form.end_station.choices = get_stations()
    return render_template('index.html', form=form)


@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.password == form.password.data:
            flash('登录成功！', 'success')
            return redirect(url_for('index'))
        flash('用户名或密码错误', 'danger')
    return render_template('login.html', form=form)


@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        existing_user = User.query.filter_by(username=form.username.data).first()
        if existing_user:
            flash('用户名已存在', 'danger')
            return redirect(url_for('register'))
        
        existing_id = User.query.filter_by(id_card=form.id_card.data).first()
        if existing_id:
            flash('身份证号已注册', 'danger')
            return redirect(url_for('register'))
        
        user = User(
            username=form.username.data,
            password=form.password.data,
            real_name=form.real_name.data,
            id_card=form.id_card.data,
            phone=form.phone.data
        )
        db.session.add(user)
        db.session.commit()
        flash('注册成功！请登录', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)


@app.route('/search')
def search():
    start_station = request.args.get('start_station', '')
    end_station = request.args.get('end_station', '')
    date_str = request.args.get('date', '')
    train_no = request.args.get('train_no', '')
    
    query = Train.query
    
    if start_station:
        query = query.filter_by(start_station=start_station)
    if end_station:
        query = query.filter_by(end_station=end_station)
    if date_str:
        try:
            search_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            query = query.filter_by(date=search_date)
        except:
            pass
    if train_no:
        query = query.filter(Train.train_no.contains(train_no))
    
    trains = query.all()
    
    result = []
    for train in trains:
        result.append({
            'id': train.id,
            'train_no': train.train_no,
            'train_type': train.train_type,
            'start_station': train.start_station,
            'end_station': train.end_station,
            'departure_time': train.departure_time.strftime('%H:%M'),
            'arrival_time': train.arrival_time.strftime('%H:%M'),
            'duration': train.duration,
            'total_seats': train.total_seats,
            'available_seats': train.available_seats,
            'price': train.price,
            'date': train.date.strftime('%Y-%m-%d')
        })
    
    return jsonify({'success': True, 'trains': result})


@app.route('/api/train/<int:train_id>')
def get_train_detail(train_id):
    train = Train.query.get_or_404(train_id)
    return jsonify({
        'id': train.id,
        'train_no': train.train_no,
        'train_type': train.train_type,
        'start_station': train.start_station,
        'end_station': train.end_station,
        'departure_time': train.departure_time.strftime('%H:%M'),
        'arrival_time': train.arrival_time.strftime('%H:%M'),
        'duration': train.duration,
        'total_seats': train.total_seats,
        'available_seats': train.available_seats,
        'price': train.price,
        'date': train.date.strftime('%Y-%m-%d')
    })


@app.route('/book/<int:train_id>', methods=['GET', 'POST'])
def book(train_id):
    train = Train.query.get_or_404(train_id)
    form = BookForm()
    
    if form.validate_on_submit():
        if train.available_seats <= 0:
            flash('余票不足，无法预订', 'danger')
            return redirect(url_for('index'))
        
        order_no = f"ORD{datetime.now().strftime('%Y%m%d%H%M%S')}"
        seat_no = f"{train.total_seats - train.available_seats + 1:03d}"
        
        order = Order(
            order_no=order_no,
            user_id=1,
            train_id=train.id,
            seat_no=seat_no,
            passenger_name=form.passenger_name.data,
            passenger_id=form.passenger_id.data,
            total_price=train.price
        )
        
        train.available_seats -= 1
        
        db.session.add(order)
        db.session.commit()
        
        flash(f'预订成功！订单号：{order_no}', 'success')
        return redirect(url_for('orders'))
    
    return render_template('book.html', form=form, train=train)


@app.route('/orders')
def orders():
    orders = Order.query.order_by(Order.create_time.desc()).all()
    return render_template('orders.html', orders=orders)


@app.route('/order/<int:order_id>')
def order_detail(order_id):
    order = Order.query.get_or_404(order_id)
    return render_template('order_detail.html', order=order)


@app.route('/timetable')
def timetable():
    trains = Train.query.all()
    return render_template('timetable.html', trains=trains)


@app.route('/api/check_seats/<int:train_id>')
def check_seats(train_id):
    train = Train.query.get_or_404(train_id)
    return jsonify({
        'success': True,
        'available_seats': train.available_seats,
        'train_no': train.train_no
    })


@app.route('/api/cancel_order/<int:order_id>', methods=['POST'])
def cancel_order(order_id):
    order = Order.query.get_or_404(order_id)
    if order.status == '已取消':
        return jsonify({'success': False, 'message': '订单已取消'})
    
    order.status = '已取消'
    train = Train.query.get(order.train_id)
    train.available_seats += 1
    db.session.commit()
    
    return jsonify({'success': True, 'message': '订单已取消'})


def init_db():
    db.create_all()
    
    if Train.query.count() == 0:
        from datetime import time
        
        test_trains = [
            ('G1', '高铁', '北京', '上海', time(7, 0), time(11, 30), '4小时30分', 100, 100, 553.0),
            ('G2', '高铁', '上海', '北京', time(8, 0), time(12, 30), '4小时30分', 100, 95, 553.0),
            ('G101', '高铁', '北京南', '上海虹桥', time(7, 0), time(11, 55), '4小时55分', 80, 80, 598.0),
            ('G102', '高铁', '上海虹桥', '北京南', time(8, 0), time(12, 55), '4小时55分', 80, 75, 598.0),
            ('D301', '动车', '北京', '广州', time(9, 0), time(20, 30), '11小时30分', 200, 200, 709.0),
            ('D302', '动车', '广州', '北京', time(10, 0), time(21, 30), '11小时30分', 200, 180, 709.0),
            ('Z1', '直达特快', '北京', '哈尔滨', time(21, 0), time(7, 30), '10小时30分', 500, 500, 152.5),
            ('Z2', '直达特快', '哈尔滨', '北京', time(21, 0), time(7, 30), '10小时30分', 500, 480, 152.5),
            ('T101', '特快', '北京西', '深圳', time(13, 0), time(9, 10), '20小时10分', 800, 800, 251.0),
            ('K101', '快速', '北京', '温州', time(23, 20), time(5, 45), '30小时25分', 1000, 1000, 229.0),
        ]
        
        for i, (train_no, train_type, start_station, end_station, dep_time, arr_time, duration, total, available, price) in enumerate(test_trains):
            train = Train(
                train_no=train_no,
                train_type=train_type,
                start_station=start_station,
                end_station=end_station,
                departure_time=dep_time,
                arrival_time=arr_time,
                duration=duration,
                total_seats=total,
                available_seats=available,
                price=price,
                date=date.today()
            )
            db.session.add(train)
        
        if User.query.count() == 0:
            admin = User(
                username='admin',
                password='admin123',
                real_name='管理员',
                id_card='110101199001011234',
                phone='13800138000'
            )
            db.session.add(admin)
        
        db.session.commit()
        print('数据库初始化完成！')
        print('默认用户：admin / admin123')


with app.app_context():
    init_db()

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5001)
