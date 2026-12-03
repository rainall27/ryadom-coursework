import hmac
import io
import re
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from functools import wraps
from pathlib import Path
from uuid import uuid4
from flask import Blueprint, abort, current_app, g, jsonify, render_template, request, send_file, session
from PIL import Image, UnidentifiedImageError
from werkzeug.security import check_password_hash, generate_password_hash
from .db import get_db

bp = Blueprint('main', __name__)
ATTEMPTS = defaultdict(deque)
STATUSES = {'draft':'Черновик','pending':'На проверке','published':'Активно','rejected':'Отклонено','closed':'Завершено'}


@bp.before_app_request
def prepare():
    session.setdefault('csrf', secrets.token_hex(32))
    g.user = get_db().execute('SELECT id,name,email,role FROM users WHERE id=?', (session.get('uid'),)).fetchone()
    if request.path.startswith('/api/') and request.method in ('POST','PUT','DELETE','PATCH'):
        if not hmac.compare_digest(session['csrf'], request.headers.get('X-CSRF-Token','')):
            abort(403)


def auth(admin=False):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not g.user:
                abort(401)
            if admin and g.user['role'] != 'admin':
                abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return decorate


def data():
    if request.is_json:
        value = request.get_json()
        if not isinstance(value, dict):
            abort(400)
        return value
    return request.form


def fail(message, status=400):
    return jsonify(error=message), status


def integer(value, minimum=0, maximum=100000000):
    text = str(value)
    if not re.fullmatch(r'[0-9]+', text):
        raise ValueError('Нужно целое неотрицательное число.')
    result = int(text)
    if not minimum <= result <= maximum:
        raise ValueError('Число вне допустимого диапазона.')
    return result


def owned(ad_id, admin=False):
    row = get_db().execute('SELECT * FROM ads WHERE id=?', (ad_id,)).fetchone()
    if not row:
        abort(404)
    if row['user_id'] != g.user['id'] and not (admin and g.user['role']=='admin'):
        abort(403)
    return row


def history(db, ad_id, old, new, reason=''):
    db.execute('INSERT INTO status_history(ad_id,actor_id,old_status,new_status,reason) VALUES(?,?,?,?,?)',
               (ad_id,g.user['id'],old,new,reason))


def ad_fields(values):
    title = str(values.get('title','')).strip()
    description = str(values.get('description','')).strip()
    district = str(values.get('district','')).strip()
    contact = str(values.get('contact','')).strip()
    condition = values.get('condition','used')
    if not 5 <= len(title) <= 120:
        raise ValueError('Заголовок: от 5 до 120 символов.')
    if not 20 <= len(description) <= 5000:
        raise ValueError('Описание: от 20 до 5000 символов.')
    if len(district)>80 or not 5 <= len(contact)<=120 or condition not in ('new','used'):
        raise ValueError('Проверьте район, контакты и состояние товара.')
    category = integer(values.get('category_id'),1)
    city = integer(values.get('city_id'),1)
    db = get_db()
    if not db.execute('SELECT 1 FROM categories WHERE id=?',(category,)).fetchone() or not db.execute('SELECT 1 FROM cities WHERE id=?',(city,)).fetchone():
        raise ValueError('Выберите существующие категорию и город.')
    return dict(title=title,description=description,price=integer(values.get('price')),category_id=category,city_id=city,condition=condition,district=district,contact=contact)


def read_photos():
    files = [f for f in request.files.getlist('photos') if f.filename]
    if len(files)>5:
        raise ValueError('Не более 5 фотографий.')
    result=[]
    for file in files:
        content=file.read(3*1024*1024+1)
        if len(content)>3*1024*1024:
            raise ValueError('Одна фотография должна быть не больше 3 МБ.')
        try:
            with Image.open(io.BytesIO(content)) as image:
                if image.format not in ('JPEG','PNG','WEBP') or image.width*image.height>20000000:
                    raise ValueError('Допустимы JPEG, PNG, WebP до 20 млн пикселей.')
                image.load()
                image=image.convert('RGB')
                image.thumbnail((1600,1600))
                target=io.BytesIO()
                image.save(target,'WEBP',quality=85)
                result.append(target.getvalue())
        except (UnidentifiedImageError,OSError,Image.DecompressionBombError) as error:
            raise ValueError('Файл не является поддерживаемым изображением.') from error
    return result


@bp.get('/')
def home():
    return render_template('home.html')


@bp.get('/login')
@bp.get('/register')
def login_page():
    return render_template('auth.html', register=request.path=='/register')


@bp.get('/cabinet')
def cabinet():
    return render_template('cabinet.html')


@bp.get('/ads/new')
@bp.get('/ads/<int:ad_id>/edit')
def editor(ad_id=None):
    return render_template('editor.html', ad_id=ad_id)


@bp.get('/ads/<int:ad_id>')
def detail(ad_id):
    return render_template('detail.html', ad_id=ad_id)


@bp.get('/admin')
def admin_page():
    if not g.user:
        abort(401)
    if g.user['role']!='admin':
        abort(403)
    return render_template('admin.html')


@bp.get('/api/session')
def user_session():
    return jsonify(user=dict(g.user) if g.user else None,csrf=session['csrf'])


@bp.post('/api/auth/register')
def register():
    values=data()
    name=str(values.get('name','')).strip()
    email=str(values.get('email','')).strip().lower()
    password=str(values.get('password',''))
    if not 2<=len(name)<=80 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>120:
        return fail('Введите имя и корректный email.')
    if not 10<=len(password)<=128 or not re.search(r'[^\W\d_]',password) or not re.search(r'\d',password):
        return fail('Пароль: 10-128 символов, минимум одна буква и цифра.')
    db=get_db()
    try:
        with db:
            uid=db.execute('INSERT INTO users(name,email,password_hash) VALUES(?,?,?)',(name,email,generate_password_hash(password))).lastrowid
    except sqlite3.IntegrityError:
        return fail('Этот email уже зарегистрирован.',409)
    session.clear()
    session.update(uid=uid,csrf=secrets.token_hex(32))
    session.permanent=True
    return jsonify(id=uid),201


@bp.post('/api/auth/login')
def login():
    values=data()
    email=str(values.get('email','')).strip().lower()
    password=str(values.get('password',''))
    if len(email)>120 or len(password)>128:
        return fail('Неверный email или пароль.',401)
    key=(request.remote_addr,email)
    queue=ATTEMPTS[key]
    now=time.monotonic()
    while queue and queue[0]<now-300:
        queue.popleft()
    if len(queue)>=10:
        abort(429)
    queue.append(now)
    user=get_db().execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
    if not user or not check_password_hash(user['password_hash'],password):
        return fail('Неверный email или пароль.',401)
    ATTEMPTS.pop(key,None)
    session.clear()
    session.update(uid=user['id'],csrf=secrets.token_hex(32))
    session.permanent=True
    return jsonify(role=user['role'])


@bp.post('/api/auth/logout')
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.get('/api/dictionaries')
def dictionaries():
    db=get_db()
    return jsonify(categories=[dict(r) for r in db.execute('SELECT * FROM categories ORDER BY id')],cities=[dict(r) for r in db.execute('SELECT * FROM cities ORDER BY name')],statuses=STATUSES)


@bp.get('/api/ads')
def feed():
    args=request.args
    clauses=["a.status='published'"]
    params=[]
    try:
        for field in ('category_id','city_id'):
            if args.get(field):
                clauses.append(f'a.{field}=?')
                params.append(integer(args[field],1))
        for key,op in (('price_min','>='),('price_max','<=')):
            if args.get(key):
                clauses.append('a.price'+op+'?')
                params.append(integer(args[key]))
        if args.get('condition'):
            if args['condition'] not in ('new','used'):
                raise ValueError('Неизвестное состояние товара.')
            clauses.append('a.condition=?');params.append(args['condition'])
        if args.get('q'):
            if len(args['q'])>100:
                raise ValueError('Поисковая строка слишком длинная.')
            clauses.append('(instr(CASEFOLD(a.title),?)>0 OR instr(CASEFOLD(a.description),?)>0)')
            params.extend([args['q'].casefold()]*2)
        if args.get('district'):
            clauses.append('instr(CASEFOLD(a.district),?)>0');params.append(args['district'][:80].casefold())
        page=integer(args.get('page',1),1,100000)
    except ValueError as error:
        return fail(str(error))
    sort={'new':'a.id DESC','cheap':'a.price,a.id DESC','expensive':'a.price DESC,a.id DESC'}.get(args.get('sort'),'a.id DESC')
    where=' AND '.join(clauses)
    db=get_db()
    count=db.execute('SELECT count(*) FROM ads a WHERE '+where,params).fetchone()[0]
    rows=db.execute("SELECT a.id,a.title,a.price,a.condition,a.district,a.created_at,c.name category,t.name city,(SELECT id FROM photos WHERE ad_id=a.id ORDER BY position LIMIT 1) photo_id FROM ads a JOIN categories c ON c.id=a.category_id JOIN cities t ON t.id=a.city_id WHERE "+where+' ORDER BY '+sort+' LIMIT 12 OFFSET ?',params+[(page-1)*12])
    return jsonify(items=[dict(r) for r in rows],total=count,page=page,pages=(count+11)//12)


@bp.get('/api/ads/<int:ad_id>')
def get_ad(ad_id):
    db=get_db()
    row=db.execute('SELECT a.*,u.name seller,c.name category,t.name city FROM ads a JOIN users u ON u.id=a.user_id JOIN categories c ON c.id=a.category_id JOIN cities t ON t.id=a.city_id WHERE a.id=?',(ad_id,)).fetchone()
    if not row:
        abort(404)
    privileged=g.user and (g.user['id']==row['user_id'] or g.user['role']=='admin')
    if row['status']!='published' and not privileged:
        abort(404)
    result=dict(row)
    if not g.user:
        result.pop('contact')
    if not privileged:
        result.pop('rejection_reason')
    result['photos']=[dict(r) for r in db.execute('SELECT id,position FROM photos WHERE ad_id=? ORDER BY position',(ad_id,))]
    result['favorite']=bool(g.user and db.execute('SELECT 1 FROM favorites WHERE user_id=? AND ad_id=?',(g.user['id'],ad_id)).fetchone())
    result['history']=[dict(r) for r in db.execute('SELECT h.*,u.name actor FROM status_history h LEFT JOIN users u ON u.id=h.actor_id WHERE ad_id=? ORDER BY h.id',(ad_id,))] if privileged else []
    return jsonify(result)


@bp.get('/media/<int:photo_id>')
def photo(photo_id):
    row=get_db().execute('SELECT p.filename,a.status,a.user_id FROM photos p JOIN ads a ON a.id=p.ad_id WHERE p.id=?',(photo_id,)).fetchone()
    if not row or (row['status']!='published' and not (g.user and (g.user['id']==row['user_id'] or g.user['role']=='admin'))):
        abort(404)
    response=send_file(Path(current_app.config['UPLOAD_FOLDER'])/row['filename'],mimetype='image/webp',max_age=0)
    response.headers['Cache-Control']='private, no-store'
    return response


@bp.post('/api/ads')
@auth()
def create_ad():
    try:
        fields=ad_fields(data()); photos=read_photos()
    except ValueError as error:
        return fail(str(error))
    db=get_db();paths=[]
    try:
        with db:
            cursor=db.execute('INSERT INTO ads(user_id,'+','.join(fields)+') VALUES('+','.join('?' for _ in range(len(fields)+1))+')',[g.user['id']]+list(fields.values()))
            ad_id=cursor.lastrowid
            history(db,ad_id,None,'draft')
            for pos,content in enumerate(photos):
                filename=uuid4().hex+'.webp';path=Path(current_app.config['UPLOAD_FOLDER'])/filename
                path.write_bytes(content);paths.append(path)
                db.execute('INSERT INTO photos(ad_id,filename,position) VALUES(?,?,?)',(ad_id,filename,pos))
    except Exception:
        for path in paths:
            path.unlink(missing_ok=True)
        raise
    return jsonify(id=ad_id),201


@bp.put('/api/ads/<int:ad_id>')
@auth()
def update_ad(ad_id):
    row=owned(ad_id)
    if row['status']=='closed':
        return fail('Завершённое объявление нельзя редактировать.',409)
    try:
        values=data();fields=ad_fields(values);version=integer(values.get('version'),1);photos=read_photos()
    except ValueError as error:
        return fail(str(error))
    db=get_db();paths=[];old_files=[]
    try:
        with db:
            sql=','.join(f'{key}=?' for key in fields)
            cursor=db.execute('UPDATE ads SET '+sql+",status='draft',rejection_reason='',version=version+1,updated_at=CURRENT_TIMESTAMP WHERE id=? AND version=?",list(fields.values())+[ad_id,version])
            if cursor.rowcount!=1:
                abort(409)
            if row['status']!='draft':
                history(db,ad_id,row['status'],'draft','Редактирование объявления')
            if photos:
                old_files=[r[0] for r in db.execute('SELECT filename FROM photos WHERE ad_id=?',(ad_id,))]
                db.execute('DELETE FROM photos WHERE ad_id=?',(ad_id,))
                for pos,content in enumerate(photos):
                    filename=uuid4().hex+'.webp';path=Path(current_app.config['UPLOAD_FOLDER'])/filename
                    path.write_bytes(content);paths.append(path)
                    db.execute('INSERT INTO photos(ad_id,filename,position) VALUES(?,?,?)',(ad_id,filename,pos))
    except Exception:
        for path in paths:
            path.unlink(missing_ok=True)
        raise
    for name in old_files:
        (Path(current_app.config['UPLOAD_FOLDER'])/name).unlink(missing_ok=True)
    return jsonify(ok=True)


@bp.post('/api/ads/<int:ad_id>/submit')
@auth()
def submit(ad_id):
    row=owned(ad_id)
    if row['status'] not in ('draft','rejected'):
        abort(409)
    db=get_db()
    with db:
        changed=db.execute("UPDATE ads SET status='pending',rejection_reason='',version=version+1,updated_at=CURRENT_TIMESTAMP WHERE id=? AND version=?",(ad_id,row['version']))
        if not changed.rowcount:
            abort(409)
        history(db,ad_id,row['status'],'pending')
    return jsonify(ok=True)


@bp.post('/api/ads/<int:ad_id>/close')
@auth()
def close_ad(ad_id):
    row=owned(ad_id)
    if row['status']!='published':
        abort(409)
    db=get_db()
    with db:
        cursor=db.execute("UPDATE ads SET status='closed',version=version+1 WHERE id=? AND version=?",(ad_id,row['version']))
        if not cursor.rowcount:
            abort(409)
        history(db,ad_id,'published','closed','Автор завершил размещение')
    return jsonify(ok=True)


@bp.delete('/api/ads/<int:ad_id>')
@auth()
def delete_ad(ad_id):
    owned(ad_id)
    db=get_db()
    files=[r[0] for r in db.execute('SELECT filename FROM photos WHERE ad_id=?',(ad_id,))]
    with db:
        db.execute('DELETE FROM ads WHERE id=?',(ad_id,))
    for name in files:
        (Path(current_app.config['UPLOAD_FOLDER'])/name).unlink(missing_ok=True)
    return jsonify(ok=True)


@bp.get('/api/me/ads')
@auth()
def my_ads():
    return jsonify(items=[dict(r) for r in get_db().execute('SELECT id,title,price,status,rejection_reason,version FROM ads WHERE user_id=? ORDER BY id DESC',(g.user['id'],))])


@bp.get('/api/me/favorites')
@auth()
def favorites():
    return jsonify(items=[dict(r) for r in get_db().execute("SELECT a.id,a.title,a.price FROM ads a JOIN favorites f ON f.ad_id=a.id WHERE f.user_id=? AND a.status='published' ORDER BY a.id DESC",(g.user['id'],))])


@bp.post('/api/ads/<int:ad_id>/favorite')
@auth()
def favorite(ad_id):
    db=get_db()
    if not db.execute("SELECT 1 FROM ads WHERE id=? AND status='published'",(ad_id,)).fetchone():
        abort(404)
    with db:
        existing=db.execute('SELECT 1 FROM favorites WHERE user_id=? AND ad_id=?',(g.user['id'],ad_id)).fetchone()
        if existing:
            db.execute('DELETE FROM favorites WHERE user_id=? AND ad_id=?',(g.user['id'],ad_id))
        else:
            db.execute('INSERT INTO favorites VALUES(?,?)',(g.user['id'],ad_id))
    return jsonify(favorite=not bool(existing))


@bp.post('/api/ads/<int:ad_id>/complaints')
@auth()
def complaint(ad_id):
    db=get_db();values=data();reason=str(values.get('reason','')).strip()
    row=db.execute("SELECT user_id FROM ads WHERE id=? AND status='published'",(ad_id,)).fetchone()
    if not row:
        abort(404)
    if row['user_id']==g.user['id']:
        return fail('Нельзя пожаловаться на своё объявление.')
    if not 10<=len(reason)<=1000:
        return fail('Причина жалобы: от 10 до 1000 символов.')
    try:
        with db:
            db.execute('INSERT INTO complaints(ad_id,user_id,reason) VALUES(?,?,?)',(ad_id,g.user['id'],reason))
    except sqlite3.IntegrityError:
        return fail('Вы уже отправили жалобу на это объявление.',409)
    return jsonify(ok=True),201


@bp.get('/api/admin/overview')
@auth(admin=True)
def overview():
    db=get_db()
    return jsonify(stats={s:db.execute('SELECT count(*) FROM ads WHERE status=?',(s,)).fetchone()[0] for s in STATUSES},
                   queue=[dict(r) for r in db.execute("SELECT a.id,a.title,u.name seller,a.version FROM ads a JOIN users u ON u.id=a.user_id WHERE a.status='pending' ORDER BY a.id")],
                   complaints=[dict(r) for r in db.execute("SELECT c.*,a.title FROM complaints c JOIN ads a ON a.id=c.ad_id ORDER BY c.id DESC")])


@bp.post('/api/admin/ads/<int:ad_id>/decision')
@auth(admin=True)
def decision(ad_id):
    db=get_db();values=data();action=values.get('action');reason=str(values.get('reason','')).strip()
    try:
        version=integer(values.get('version'),1)
    except ValueError as error:
        return fail(str(error))
    row=db.execute('SELECT * FROM ads WHERE id=?',(ad_id,)).fetchone()
    if not row:
        abort(404)
    allowed=(row['status']=='pending' and action in ('published','rejected')) or (row['status']=='published' and action=='rejected')
    if not allowed:
        abort(409)
    if action=='rejected' and not 10<=len(reason)<=1000:
        return fail('Укажите причину отклонения: 10-1000 символов.')
    with db:
        cursor=db.execute('UPDATE ads SET status=?,rejection_reason=?,version=version+1,updated_at=CURRENT_TIMESTAMP WHERE id=? AND version=?',(action,reason if action=='rejected' else '',ad_id,version))
        if not cursor.rowcount:
            abort(409)
        history(db,ad_id,row['status'],action,reason)
    return jsonify(ok=True)


@bp.post('/api/admin/complaints/<int:complaint_id>/resolve')
@auth(admin=True)
def resolve(complaint_id):
    resolution=str(data().get('resolution','')).strip()
    if not 10<=len(resolution)<=1000:
        return fail('Опишите решение: 10-1000 символов.')
    db=get_db()
    with db:
        cursor=db.execute("UPDATE complaints SET status='resolved',resolution=? WHERE id=? AND status='open'",(resolution,complaint_id))
        if not cursor.rowcount:
            abort(409)
    return jsonify(ok=True)


@bp.get('/api/docs')
def api_docs():
    return render_template('api.html')
