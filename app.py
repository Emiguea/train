import os
import time
import random
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, DateField, SelectField, SubmitField, PasswordField
from wtforms.validators import DataRequired, Length
from datetime import datetime, date, time
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import text, exc

basedir = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.config['SECRET_KEY'] = 'train_ticket_secret_key_2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'train_ticket.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ECHO'] = False

db = SQLAlchemy(app)

ORDER_NO_ATTEMPTS = 5


def generate_order_no(prefix='ORD', suffix=None):
    """
    生成唯一订单号
    
    格式：前缀 + 毫秒时间戳 + 3位随机数 [+ 可选后缀]
    示例：ORD1713520245123891, ORD1713520245123891_W123
    
    特点：
    1. 毫秒级时间戳（13位）- 比秒精确1000倍
    2. 3位随机数 - 同一毫秒内可区分1000个订单
    3. 可选后缀 - 用于进一步降低冲突概率（如候补订单ID）
    """
    timestamp_ms = int(time.time() * 1000)
    random_num = random.randint(100, 999)
    base = f"{prefix}{timestamp_ms}{random_num}"
    if suffix:
        return f"{base}_{suffix}"
    return base


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=True)
    password = db.Column(db.String(120), nullable=False)
    real_name = db.Column(db.String(80), nullable=False)
    id_card = db.Column(db.String(18), unique=True, nullable=False)
    phone = db.Column(db.String(11), nullable=False)
    orders = db.relationship('Order', backref='user', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method='pbkdf2:sha256')

    def check_password(self, password):
        if self.password_hash:
            return check_password_hash(self.password_hash, password)
        return self.password == password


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


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_no = db.Column(db.String(30), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    train_id = db.Column(db.Integer, db.ForeignKey('train.id'), nullable=False)
    seat_no = db.Column(db.String(20), nullable=False)
    passenger_name = db.Column(db.String(80), nullable=False)
    passenger_id = db.Column(db.String(18), nullable=False)
    status = db.Column(db.String(20), default='已支付')
    create_time = db.Column(db.DateTime, default=datetime.utcnow)
    total_price = db.Column(db.Float, nullable=False)
    refund_time = db.Column(db.DateTime)
    refund_amount = db.Column(db.Float, default=0)
    changed_from_id = db.Column(db.Integer, db.ForeignKey('order.id'))
    changed_to_id = db.Column(db.Integer, db.ForeignKey('order.id'))
    original_price = db.Column(db.Float)


class WaitListOrder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    wait_no = db.Column(db.String(30), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    train_id = db.Column(db.Integer, db.ForeignKey('train.id'), nullable=False)
    passenger_name = db.Column(db.String(80), nullable=False)
    passenger_id = db.Column(db.String(18), nullable=False)
    status = db.Column(db.String(20), default='等待中')
    create_time = db.Column(db.DateTime, default=datetime.utcnow)
    processed_time = db.Column(db.DateTime)
    related_order_id = db.Column(db.Integer, db.ForeignKey('order.id'))
    priority = db.Column(db.Integer, default=0)
    related_order = db.relationship('Order', foreign_keys=[related_order_id], backref='waitlist_orders')
    train = db.relationship('Train', backref='waitlist_orders')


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


class ChangeTrainForm(FlaskForm):
    new_train_id = SelectField('选择新车次', validators=[DataRequired()], choices=[])
    submit = SubmitField('确认改签')


class WaitListForm(FlaskForm):
    passenger_name = StringField('乘客姓名', validators=[DataRequired()])
    passenger_id = StringField('身份证号', validators=[DataRequired(), Length(min=18, max=18)])
    submit = SubmitField('确认候补')


STATIONS = [
    '北京', '上海', '广州', '深圳', '杭州', '南京', '武汉', '成都',
    '西安', '重庆', '天津', '苏州', '郑州', '长沙', '东莞', '青岛',
    '合肥', '福州', '厦门', '哈尔滨', '沈阳', '大连', '济南', '昆明'
]


def get_stations():
    return [(station, station) for station in STATIONS]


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
        if user and user.check_password(form.password.data):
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
            password='',
            real_name=form.real_name.data,
            id_card=form.id_card.data,
            phone=form.phone.data
        )
        user.set_password(form.password.data)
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
        for attempt in range(ORDER_NO_ATTEMPTS):
            try:
                result = db.session.execute(
                    text("""
                        UPDATE train 
                        SET available_seats = available_seats - 1 
                        WHERE id = :train_id AND available_seats > 0
                    """),
                    {"train_id": train_id}
                )
                db.session.flush()
                
                if result.rowcount == 0:
                    db.session.rollback()
                    flash('余票不足，无法预订', 'danger')
                    return redirect(url_for('index'))
                
                updated_train = Train.query.get(train_id)
                order_no = generate_order_no('ORD')
                seat_no = f"{updated_train.total_seats - updated_train.available_seats:03d}"
                
                order = Order(
                    order_no=order_no,
                    user_id=1,
                    train_id=train_id,
                    seat_no=seat_no,
                    passenger_name=form.passenger_name.data,
                    passenger_id=form.passenger_id.data,
                    total_price=updated_train.price
                )
                
                db.session.add(order)
                db.session.commit()
                
                flash(f'预订成功！订单号：{order_no}', 'success')
                return redirect(url_for('orders'))
                
            except exc.IntegrityError:
                db.session.rollback()
                if attempt == ORDER_NO_ATTEMPTS - 1:
                    flash('预订失败，请稍后重试', 'danger')
                    return redirect(url_for('index'))
            except Exception as e:
                db.session.rollback()
                flash(f'预订失败：{str(e)}', 'danger')
                return redirect(url_for('index'))
        
        flash('预订失败，请稍后重试', 'danger')
        return redirect(url_for('index'))
    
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
    try:
        order = Order.query.get_or_404(order_id)
        if order.status == '已取消':
            return jsonify({'success': False, 'message': '订单已取消'})
        
        order.status = '已取消'
        
        db.session.execute(
            text("UPDATE train SET available_seats = available_seats + 1 WHERE id = :train_id"),
            {"train_id": order.train_id}
        )
        
        process_wait_list(order.train_id)
        db.session.commit()
        
        return jsonify({'success': True, 'message': '订单已取消'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': f'取消失败：{str(e)}'})


def process_wait_list(train_id):
    waiting_orders = WaitListOrder.query.filter_by(
        train_id=train_id, 
        status='等待中'
    ).order_by(WaitListOrder.priority.asc(), WaitListOrder.create_time.asc()).all()
    
    for wait_order in waiting_orders:
        result = db.session.execute(
            text("""
                UPDATE train 
                SET available_seats = available_seats - 1 
                WHERE id = :train_id AND available_seats > 0
            """),
            {"train_id": train_id}
        )
        db.session.flush()
        
        if result.rowcount == 0:
            break
        
        train = Train.query.get(train_id)
        order_no = generate_order_no('ORD', f'W{wait_order.id}')
        seat_no = f"{train.total_seats - train.available_seats:03d}"
        
        for attempt in range(ORDER_NO_ATTEMPTS):
            try:
                new_order = Order(
                    order_no=order_no,
                    user_id=wait_order.user_id,
                    train_id=train_id,
                    seat_no=seat_no,
                    passenger_name=wait_order.passenger_name,
                    passenger_id=wait_order.passenger_id,
                    total_price=train.price
                )
                
                wait_order.status = '已成功'
                wait_order.processed_time = datetime.utcnow()
                
                db.session.add(new_order)
                db.session.flush()
                wait_order.related_order_id = new_order.id
                break
            except exc.IntegrityError:
                db.session.rollback()
                if attempt == ORDER_NO_ATTEMPTS - 1:
                    wait_order.status = '等待中'
                    db.session.flush()
                    break
                order_no = generate_order_no('ORD', f'W{wait_order.id}')


@app.route('/waitlist/<int:train_id>', methods=['GET', 'POST'])
def waitlist(train_id):
    train = Train.query.get_or_404(train_id)
    form = WaitListForm()
    
    if train.available_seats > 0:
        flash('该车次还有余票，无需候补', 'warning')
        return redirect(url_for('book', train_id=train_id))
    
    if form.validate_on_submit():
        existing_wait = WaitListOrder.query.filter_by(
            train_id=train_id,
            passenger_id=form.passenger_id.data,
            status='等待中'
        ).first()
        
        if existing_wait:
            flash('您已在该车次的候补列表中', 'warning')
            return redirect(url_for('waitlist_orders'))
        
        max_priority = db.session.query(db.func.max(WaitListOrder.priority)).filter_by(train_id=train_id).scalar() or 0
        
        wait_no = f"WL{datetime.now().strftime('%Y%m%d%H%M%S')}"
        wait_order = WaitListOrder(
            wait_no=wait_no,
            user_id=1,
            train_id=train_id,
            passenger_name=form.passenger_name.data,
            passenger_id=form.passenger_id.data,
            priority=max_priority + 1
        )
        
        db.session.add(wait_order)
        db.session.commit()
        
        flash(f'候补成功！候补号：{wait_no}', 'success')
        return redirect(url_for('waitlist_orders'))
    
    wait_count = WaitListOrder.query.filter_by(train_id=train_id, status='等待中').count()
    
    return render_template('waitlist.html', form=form, train=train, wait_count=wait_count)


@app.route('/waitlist_orders')
def waitlist_orders():
    waitlist_orders = WaitListOrder.query.order_by(WaitListOrder.create_time.desc()).all()
    return render_template('waitlist_orders.html', waitlist_orders=waitlist_orders)


@app.route('/api/cancel_waitlist/<int:wait_id>', methods=['POST'])
def cancel_waitlist(wait_id):
    wait_order = WaitListOrder.query.get_or_404(wait_id)
    
    if wait_order.status != '等待中':
        return jsonify({'success': False, 'message': '只能取消等待中的候补'})
    
    wait_order.status = '已取消'
    wait_order.processed_time = datetime.utcnow()
    
    lower_priority_orders = WaitListOrder.query.filter(
        WaitListOrder.train_id == wait_order.train_id,
        WaitListOrder.priority > wait_order.priority,
        WaitListOrder.status == '等待中'
    ).all()
    
    for order in lower_priority_orders:
        order.priority -= 1
    
    db.session.commit()
    return jsonify({'success': True, 'message': '候补已取消'})


@app.route('/refund/<int:order_id>', methods=['GET', 'POST'])
def refund(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.status != '已支付':
        flash('该订单无法退票', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    hours_before_departure = 24
    if hours_before_departure >= 24:
        refund_rate = 1.0
        refund_desc = '全额退款'
    elif hours_before_departure >= 8:
        refund_rate = 0.95
        refund_desc = '95%退款（距发车8-24小时）'
    elif hours_before_departure >= 2:
        refund_rate = 0.90
        refund_desc = '90%退款（距发车2-8小时）'
    else:
        refund_rate = 0.80
        refund_desc = '80%退款（距发车不足2小时）'
    
    refund_amount = round(order.total_price * refund_rate, 2)
    
    if request.method == 'POST':
        try:
            order.status = '已退票'
            order.refund_time = datetime.utcnow()
            order.refund_amount = refund_amount
            
            db.session.execute(
                text("UPDATE train SET available_seats = available_seats + 1 WHERE id = :train_id"),
                {"train_id": order.train_id}
            )
            
            process_wait_list(order.train_id)
            db.session.commit()
            
            flash(f'退票成功！退款金额：¥{refund_amount}', 'success')
            return redirect(url_for('order_detail', order_id=order_id))
        except Exception as e:
            db.session.rollback()
            flash(f'退票失败：{str(e)}', 'danger')
            return redirect(url_for('order_detail', order_id=order_id))
    
    return render_template('refund.html', order=order, refund_amount=refund_amount, refund_desc=refund_desc)


@app.route('/change/<int:order_id>', methods=['GET', 'POST'])
def change_train(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.status != '已支付':
        flash('该订单无法改签', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    form = ChangeTrainForm()
    
    original_train = Train.query.get(order.train_id)
    
    available_trains = Train.query.filter(
        Train.start_station == original_train.start_station,
        Train.end_station == original_train.end_station,
        Train.id != original_train.id,
        Train.available_seats > 0
    ).all()
    
    form.new_train_id.choices = [(t.id, f'{t.train_no} ({t.start_station}->{t.end_station}) - ¥{t.price}') for t in available_trains]
    
    if form.validate_on_submit():
        for attempt in range(ORDER_NO_ATTEMPTS):
            try:
                new_train_id = form.new_train_id.data
                new_train = Train.query.get(new_train_id)
                
                if not new_train:
                    flash('选择的车次不存在', 'danger')
                    return redirect(url_for('change_train', order_id=order_id))
                
                deduct_result = db.session.execute(
                    text("""
                        UPDATE train 
                        SET available_seats = available_seats - 1 
                        WHERE id = :train_id AND available_seats > 0
                    """),
                    {"train_id": new_train_id}
                )
                db.session.flush()
                
                if deduct_result.rowcount == 0:
                    db.session.rollback()
                    flash('选择的车次无余票', 'danger')
                    return redirect(url_for('change_train', order_id=order_id))
                
                new_train = Train.query.get(new_train_id)
                original_train = Train.query.get(order.train_id)
                
                price_diff = new_train.price - original_train.price
                new_seat_no = f"{new_train.total_seats - new_train.available_seats:03d}"
                new_order_no = generate_order_no('ORD', f'C{order.id}')
                
                new_order = Order(
                    order_no=new_order_no,
                    user_id=order.user_id,
                    train_id=new_train_id,
                    seat_no=new_seat_no,
                    passenger_name=order.passenger_name,
                    passenger_id=order.passenger_id,
                    total_price=new_train.price,
                    changed_from_id=order.id,
                    original_price=original_train.price
                )
                
                order.status = '已改签'
                order.changed_to_id = new_order.id
                order.refund_amount = max(0, -price_diff) if price_diff < 0 else 0
                
                db.session.execute(
                    text("UPDATE train SET available_seats = available_seats + 1 WHERE id = :train_id"),
                    {"train_id": original_train.id}
                )
                
                process_wait_list(original_train.id)
                
                db.session.add(new_order)
                db.session.commit()
                
                if price_diff > 0:
                    flash(f'改签成功！需补差价：¥{price_diff}', 'success')
                elif price_diff < 0:
                    flash(f'改签成功！退还差价：¥{abs(price_diff)}', 'success')
                else:
                    flash('改签成功！', 'success')
                
                return redirect(url_for('order_detail', order_id=new_order.id))
                
            except exc.IntegrityError:
                db.session.rollback()
                if attempt == ORDER_NO_ATTEMPTS - 1:
                    flash('改签失败，请稍后重试', 'danger')
                    return redirect(url_for('change_train', order_id=order_id))
            except Exception as e:
                db.session.rollback()
                flash(f'改签失败：{str(e)}', 'danger')
                return redirect(url_for('change_train', order_id=order_id))
        
        flash('改签失败，请稍后重试', 'danger')
        return redirect(url_for('change_train', order_id=order_id))
    
    return render_template('change.html', form=form, order=order, original_train=original_train)


@app.route('/api/waitlist_status/<int:train_id>')
def waitlist_status(train_id):
    wait_count = WaitListOrder.query.filter_by(train_id=train_id, status='等待中').count()
    train = Train.query.get_or_404(train_id)
    
    return jsonify({
        'success': True,
        'available_seats': train.available_seats,
        'waitlist_count': wait_count,
        'can_book': train.available_seats > 0
    })


@app.route('/orders_filter')
def orders_filter():
    status_filter = request.args.get('status', 'all')
    query = Order.query
    
    if status_filter == 'paid':
        query = query.filter_by(status='已支付')
    elif status_filter == 'refunded':
        query = query.filter_by(status='已退票')
    elif status_filter == 'changed':
        query = query.filter_by(status='已改签')
    elif status_filter == 'cancelled':
        query = query.filter_by(status='已取消')
    
    orders = query.order_by(Order.create_time.desc()).all()
    return render_template('orders.html', orders=orders, status_filter=status_filter)


@app.route('/refund_orders')
def refund_orders():
    refund_orders = Order.query.filter(
        Order.status.in_(['已退票', '已改签'])
    ).order_by(Order.create_time.desc()).all()
    return render_template('refund_orders.html', orders=refund_orders)


@app.route('/api/get_change_history/<int:order_id>')
def get_change_history(order_id):
    order = Order.query.get_or_404(order_id)
    
    history = []
    
    if order.changed_from_id:
        from_order = Order.query.get(order.changed_from_id)
        if from_order:
            history.append({
                'type': 'from',
                'order_no': from_order.order_no,
                'train_no': from_order.train.train_no,
                'date': from_order.train.date.strftime('%Y-%m-%d'),
                'price': from_order.total_price
            })
    
    if order.changed_to_id:
        to_order = Order.query.get(order.changed_to_id)
        if to_order:
            history.append({
                'type': 'to',
                'order_no': to_order.order_no,
                'train_no': to_order.train.train_no,
                'date': to_order.train.date.strftime('%Y-%m-%d'),
                'price': to_order.total_price
            })
    
    return jsonify({
        'success': True,
        'history': history,
        'current': {
            'order_no': order.order_no,
            'status': order.status,
            'refund_amount': order.refund_amount,
            'refund_time': order.refund_time.strftime('%Y-%m-%d %H:%M') if order.refund_time else None
        }
    })


def migrate_db():
    """处理数据库迁移，添加缺失的列"""
    try:
        from sqlalchemy import inspect
        inspector = inspect(db.engine)
        
        if 'user' in inspector.get_table_names():
            columns = [col['name'] for col in inspector.get_columns('user')]
            if 'password_hash' not in columns:
                print('正在添加 password_hash 列到 user 表...')
                db.session.execute(text('ALTER TABLE user ADD COLUMN password_hash VARCHAR(256)'))
                db.session.commit()
                print('password_hash 列添加成功！')
                
                print('正在为现有用户设置密码哈希...')
                users = User.query.all()
                for user in users:
                    if not user.password_hash and user.password:
                        user.set_password(user.password)
                db.session.commit()
                print(f'已为 {len(users)} 个用户设置密码哈希！')
    except Exception as e:
        print(f'数据库迁移警告: {e}')
        db.session.rollback()


def init_db():
    db.create_all()
    
    migrate_db()
    
    if Train.query.count() == 0:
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
                password='',
                real_name='管理员',
                id_card='110101199001011234',
                phone='13800138000'
            )
            admin.set_password('admin123')
            db.session.add(admin)
        
        db.session.commit()
        print('数据库初始化完成！')
        print('默认用户：admin / admin123')


def try_init_db():
    db_path = os.path.join(basedir, 'train_ticket.db')
    
    if os.path.exists(db_path):
        print(f'数据库已存在: {db_path}')
        
        try:
            from sqlalchemy import create_engine, inspect
            temp_engine = create_engine(f'sqlite:///{db_path}')
            inspector = inspect(temp_engine)
            
            if 'user' in inspector.get_table_names():
                columns = [col['name'] for col in inspector.get_columns('user')]
                if 'password_hash' not in columns:
                    print('警告：数据库缺少 password_hash 列')
                    print('登录时将使用明文密码比较（向后兼容）')
                    print('如需使用密码哈希，请删除 train_ticket.db 后重启应用')
                else:
                    print('数据库结构正常')
            temp_engine.dispose()
        except Exception as e:
            print(f'数据库检查警告: {e}')
    else:
        print('数据库不存在，将创建新数据库')
    
    try:
        with app.app_context():
            init_db()
        print('数据库初始化完成')
    except Exception as e:
        print(f'数据库初始化警告: {e}')
        print('尝试继续启动应用...')

if __name__ == '__main__':
    print('='*50)
    print('火车售票管理系统启动中...')
    print(f'访问地址: http://127.0.0.1:5001/')
    print('='*50)
    
    try_init_db()
    
    app.run(debug=False, host='127.0.0.1', port=5001)
