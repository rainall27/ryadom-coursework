import io
import sqlite3
import pytest
from PIL import Image
from backend.db import get_db,migrate
from conftest import token,login,fields,create,publish

def test_registration_session_and_role(client):
    response=client.post('/api/auth/register',json={'name':'Новый участник','email':'new@example.test','password':'GoodPassword123','role':'admin'},headers=token(client))
    assert response.status_code==201
    assert client.get('/api/session').json['user']['role']=='user'
    assert client.get('/api/admin/overview').status_code==403

@pytest.mark.parametrize('password',['short1','12345678900','onlyletterslong','x'*129])
def test_registration_password_rules(client,password):
    assert client.post('/api/auth/register',json={'name':'Автор','email':'new@example.test','password':password},headers=token(client)).status_code==400

def test_duplicate_email_case_insensitive(client):
    assert client.post('/api/auth/register',json={'name':'Другой автор','email':'OWNER@EXAMPLE.TEST','password':'Password12345'},headers=token(client)).status_code==409

def test_csrf_and_rotated_token(client):
    old=token(client)
    assert client.post('/api/auth/login',json={}).status_code==403
    login(client)
    assert client.post('/api/auth/logout',headers=old).status_code==403
    assert client.post('/api/auth/logout',headers=token(client)).status_code==200
    assert client.get('/api/session').json['user'] is None

def test_wrong_login_and_sql_injection(client):
    assert client.post('/api/auth/login',json={'email':"' OR 1=1 --",'password':'wrong'},headers=token(client)).status_code==401

def test_guest_cannot_create(client):
    assert client.post('/api/ads',json=fields(),headers=token(client)).status_code==401

def test_full_moderation_lifecycle(app,client):
    login(client);ad=create(client)
    assert client.get('/api/ads').json['total']==0
    assert client.post(f'/api/ads/{ad}/submit',json={},headers=token(client)).status_code==200
    assert client.post(f'/api/ads/{ad}/submit',json={},headers=token(client)).status_code==409
    login(client,'admin@example.test')
    assert len(client.get('/api/admin/overview').json['queue'])==1
    version=client.get(f'/api/ads/{ad}').json['version']
    assert client.post(f'/api/admin/ads/{ad}/decision',json={'action':'rejected','reason':'x','version':version},headers=token(client)).status_code==400
    assert client.post(f'/api/admin/ads/{ad}/decision',json={'action':'rejected','reason':'Добавьте подробное описание товара.','version':version},headers=token(client)).status_code==200
    login(client);value=client.get(f'/api/ads/{ad}').json
    assert value['status']=='rejected'
    assert client.put(f'/api/ads/{ad}',json=fields(version=value['version']),headers=token(client)).status_code==200
    assert client.get(f'/api/ads/{ad}').json['status']=='draft'
    client.post(f'/api/ads/{ad}/submit',json={},headers=token(client))
    login(client,'admin@example.test');version=client.get(f'/api/ads/{ad}').json['version']
    assert client.post(f'/api/admin/ads/{ad}/decision',json={'action':'published','version':version},headers=token(client)).status_code==200
    assert client.get('/api/ads').json['total']==1
    login(client)
    assert client.post(f'/api/ads/{ad}/close',json={},headers=token(client)).status_code==200
    assert client.put(f'/api/ads/{ad}',json=fields(version=version),headers=token(client)).status_code==409
    assert client.get('/api/ads').json['total']==0
    assert len(client.get(f'/api/ads/{ad}').json['history'])==7

def test_owner_and_visibility(app,client):
    login(client);ad=create(client)
    login(client,'buyer@example.test')
    assert client.get(f'/api/ads/{ad}').status_code==404
    assert client.put(f'/api/ads/{ad}',json=fields(version=1),headers=token(client)).status_code==403
    assert client.delete(f'/api/ads/{ad}',headers=token(client)).status_code==403
    publish(app,ad)
    assert client.get(f'/api/ads/{ad}').json['contact']=='owner@example.test'
    client.post('/api/auth/logout',headers=token(client))
    assert 'contact' not in client.get(f'/api/ads/{ad}').json

def test_optimistic_lock(app,client):
    login(client);ad=create(client)
    assert client.put(f'/api/ads/{ad}',json=fields(version=1),headers=token(client)).status_code==200
    assert client.put(f'/api/ads/{ad}',json=fields(title='Устаревшее изменение',version=1),headers=token(client)).status_code==409
    assert client.get(f'/api/ads/{ad}').json['title']=='Кресло для дома'

@pytest.mark.parametrize('changes',[{'title':'x'},{'description':'short'},{'price':-1},{'price':'1.5'},{'category_id':999},{'city_id':999},{'condition':'broken'},{'contact':'x'}])
def test_ad_validation(client,changes):
    login(client)
    assert client.post('/api/ads',json=fields(**changes),headers=token(client)).status_code==400

def test_search_filters_and_pagination(app,client):
    login(client)
    for i in range(14):
        ad=create(client,title=f'Велосипед городской {i}',price=100+i);publish(app,ad)
    assert client.get('/api/ads?q=ВЕЛОСИПЕД&price_min=105&price_max=110').json['total']==6
    assert len(client.get('/api/ads?page=2').json['items'])==2
    assert client.get('/api/ads?sort=cheap').json['items'][0]['price']==100
    assert client.get('/api/ads?q=%27%20OR%201=1').json['total']==0
    assert client.get('/api/ads?condition=new').json['total']==0
    assert client.get('/api/ads?district=ЦЕНТР').json['total']==14
    assert client.get('/api/ads?page=-1').status_code==400

def test_photos_are_verified_private_and_removed(app,client):
    login(client);image=io.BytesIO();Image.new('RGB',(40,40),'red').save(image,'PNG');image.seek(0)
    response=client.post('/api/ads',data={**fields(),'photos':(image,'test.png')},headers=token(client))
    assert response.status_code==201;ad=response.json['id'];photo=client.get(f'/api/ads/{ad}').json['photos'][0]['id']
    assert client.get(f'/media/{photo}').status_code==200
    guest=app.test_client();assert guest.get(f'/media/{photo}').status_code==404
    publish(app,ad);assert guest.get(f'/media/{photo}').status_code==200
    assert client.delete(f'/api/ads/{ad}',headers=token(client)).status_code==200
    assert client.get(f'/media/{photo}').status_code==404
    assert not list(__import__('pathlib').Path(app.config['UPLOAD_FOLDER']).glob('*.webp'))

def test_fake_photo_rejected(client):
    login(client)
    assert client.post('/api/ads',data={**fields(),'photos':(io.BytesIO(b'<script>bad</script>'),'x.png')},headers=token(client)).status_code==400

def test_favorites_complaints_and_resolution(app,client):
    login(client);ad=create(client);publish(app,ad)
    assert client.post(f'/api/ads/{ad}/complaints',json={'reason':'Проверка собственной записи'},headers=token(client)).status_code==400
    login(client,'buyer@example.test')
    assert client.post(f'/api/ads/{ad}/favorite',json={},headers=token(client)).json['favorite']
    assert len(client.get('/api/me/favorites').json['items'])==1
    assert not client.post(f'/api/ads/{ad}/favorite',json={},headers=token(client)).json['favorite']
    assert client.post(f'/api/ads/{ad}/complaints',json={'reason':'Описание содержит недостоверные сведения.'},headers=token(client)).status_code==201
    assert client.post(f'/api/ads/{ad}/complaints',json={'reason':'Повторная жалоба на объявление.'},headers=token(client)).status_code==409
    assert client.post('/api/admin/complaints/1/resolve',json={'resolution':'Проверено модератором.'},headers=token(client)).status_code==403
    login(client,'admin@example.test')
    assert client.post('/api/admin/complaints/1/resolve',json={'resolution':'Нарушение не подтвердилось.'},headers=token(client)).status_code==200
    assert client.get('/api/admin/overview').json['complaints'][0]['status']=='resolved'

def test_constraints_and_migration(app):
    with app.app_context():
        migrate();db=get_db()
        assert db.execute('SELECT count(*) FROM schema_migrations').fetchone()[0]==1
        with pytest.raises(sqlite3.IntegrityError):
            with db:db.execute("INSERT INTO favorites VALUES(999,999)")

def test_security_headers_and_errors(client):
    response=client.get('/')
    assert response.headers['X-Content-Type-Options']=='nosniff'
    assert "frame-ancestors 'none'" in response.headers['Content-Security-Policy']
    assert 'HttpOnly' in response.headers['Set-Cookie']
    assert client.get('/api/unknown').status_code==404
    assert client.get('/missing').status_code==404

def test_xss_is_stored_as_text(app,client):
    login(client);ad=create(client,title='<script>alert(1)</script>');publish(app,ad)
    assert client.get(f'/api/ads/{ad}').json['title']=='<script>alert(1)</script>'

def test_json_shape_is_validated(client):
    assert client.post('/api/auth/register',json=[],headers=token(client)).status_code==400
