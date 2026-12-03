import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import create_app
from backend.db import migrate,get_db
from werkzeug.security import generate_password_hash

@pytest.fixture
def app(tmp_path):
    app=create_app({'TESTING':True,'SECRET_KEY':'testing-key','DATABASE':str(tmp_path/'test.db'),'UPLOAD_FOLDER':str(tmp_path/'uploads')})
    with app.app_context():
        migrate();db=get_db()
        with db:
            db.execute("INSERT INTO categories(name) VALUES('Мебель')")
            db.execute("INSERT INTO cities(name) VALUES('Москва')")
            for name,email,role in [('Автор','owner@example.test','user'),('Покупатель','buyer@example.test','user'),('Администратор','admin@example.test','admin')]:
                db.execute('INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)',(name,email,generate_password_hash('TestPass12345'),role))
    return app

@pytest.fixture
def client(app):
    return app.test_client()

def token(client):
    return {'X-CSRF-Token':client.get('/api/session').json['csrf']}

def login(client,email='owner@example.test'):
    result=client.post('/api/auth/login',json={'email':email,'password':'TestPass12345'},headers=token(client))
    assert result.status_code==200
    return token(client)

def fields(**kwargs):
    value={'title':'Кресло для дома','description':'Удобное кресло в хорошем состоянии, самовывоз.','price':2500,'category_id':1,'city_id':1,'condition':'used','district':'Центр','contact':'owner@example.test'}
    value.update(kwargs);return value

def create(client,**kwargs):
    response=client.post('/api/ads',json=fields(**kwargs),headers=token(client));assert response.status_code==201,response.json
    return response.json['id']

def publish(app,ad_id):
    with app.app_context():
        db=get_db()
        with db:db.execute("UPDATE ads SET status='published' WHERE id=?",(ad_id,))
