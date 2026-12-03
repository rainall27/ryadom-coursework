from pathlib import Path
from PIL import Image, ImageDraw
from werkzeug.security import generate_password_hash
from flask import current_app
from .db import get_db

CATEGORIES=['Мебель и интерьер','Электроника','Спорт и отдых','Книги и хобби','Одежда и аксессуары','Для дома']
CITIES=['Москва','Санкт-Петербург','Казань','Тула']
ITEMS=[('Кресло для спокойных вечеров',7200,1,'chair','#e8c99c'),('Плёночный фотоаппарат',12500,2,'camera','#c2d5c9'),('Городской велосипед',18900,3,'bike','#d6dfb4'),('Настольная лампа',2400,6,'lamp','#dfc1af'),('Полка из светлого дерева',3800,1,'shelf','#d4d9dc'),('Коллекция книг об искусстве',3100,4,'books','#d9c6dc'),('Рюкзак для прогулок',1900,5,'bag','#c2d7df'),('Керамический чайник',1600,6,'pot','#e5d7bc'),('Деревянный стул',2200,1,'chair','#cbd9c2'),('Фотоаппарат для путешествий',14500,2,'camera','#d9cec2'),('Велосипед для парка',9900,3,'bike','#c4d3df'),('Лампа с тёплым светом',1800,6,'lamp','#dfcdbb'),('Книги по фотографии',2500,4,'books','#d3d9bb'),('Дорожный рюкзак',2900,5,'bag','#d7c9b8'),('Набор полок',4200,1,'shelf','#c5d7d1'),('Чайник для заваривания',1200,6,'pot','#d8c5c8')]


def illustration(path,kind,color):
    image=Image.new('RGB',(900,660),color);d=ImageDraw.Draw(image)
    ink='#30483e';wood='#966e48';light='#f6f1e5'
    d.ellipse((180,505,740,575),fill='#000000' if False else '#b0b09a')
    if kind=='chair':
        d.rounded_rectangle((300,160,610,390),40,fill=ink);d.rounded_rectangle((270,350,640,455),25,fill='#58705c');d.line((315,440,290,550),fill=wood,width=24);d.line((585,440,620,550),fill=wood,width=24)
    elif kind=='camera':
        d.rounded_rectangle((230,250,670,455),25,fill=ink);d.rectangle((290,210,410,260),fill=ink);d.ellipse((365,245,590,465),fill='#8e9990');d.ellipse((395,275,560,435),fill='#172c27');d.ellipse((430,300,490,360),fill='#527b77');d.rectangle((265,280,340,310),fill=light)
    elif kind=='bike':
        for x in (240,620):d.ellipse((x-120,350,x+120,590),outline=ink,width=16)
        for a,b in [((240,470),(380,290)),((380,290),(465,470)),((240,470),(465,470)),((380,290),(570,290)),((570,290),(465,470)),((570,290),(620,470))]:d.line((a,b),fill='#a45a3c',width=12)
        d.line((550,230,600,230,620,260),fill=ink,width=12);d.line((350,270,405,270),fill=ink,width=13)
    elif kind=='lamp':
        d.ellipse((320,500,580,550),fill=ink);d.line((450,510,450,270),fill=wood,width=20);d.polygon([(330,170),(570,170),(630,330),(270,330)],fill=light)
    elif kind=='shelf':
        for y in (210,340,470):d.rectangle((230,y,670,y+24),fill=wood)
        d.rectangle((250,170,270,540),fill=ink);d.rectangle((630,170,650,540),fill=ink);d.rectangle((310,250,370,338),fill='#bf8765');d.ellipse((490,380,590,468),fill=light)
    elif kind=='books':
        for i,c in enumerate([ink,'#b46745',light,'#73815e']):
            x=260+i*95;d.rounded_rectangle((x,180+i*12,x+80,520),6,fill=c);d.line((x+15,250+i*12,x+65,250+i*12),fill=color,width=5)
    elif kind=='bag':
        d.arc((365,130,535,260),180,360,fill=ink,width=20);d.rounded_rectangle((300,200,600,530),55,fill=ink);d.rounded_rectangle((345,350,555,490),20,fill='#819582');d.line((330,280,570,280),fill=light,width=8)
    else:
        d.ellipse((290,260,610,530),fill=light);d.arc((520,290,720,480),260,100,fill=ink,width=25);d.polygon([(320,340),(190,280),(285,420)],fill=light);d.ellipse((330,245,570,280),fill=ink);d.ellipse((420,210,480,250),fill=ink)
    image.save(path,'WEBP',quality=90)


def seed():
    db=get_db()
    if db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
        raise ValueError('База уже содержит пользователей. Демонстрационные записи не добавлены.')
    folder=Path(current_app.config['UPLOAD_FOLDER'])
    with db:
        db.executemany('INSERT INTO categories(name) VALUES(?)',[(x,) for x in CATEGORIES])
        db.executemany('INSERT INTO cities(name) VALUES(?)',[(x,) for x in CITIES])
        for name,email,role in [('Модератор','admin@example.test','admin'),('Анна Соседова','anna@example.test','user'),('Иван Демонстрационный','ivan@example.test','user')]:
            db.execute('INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)',(name,email,generate_password_hash('DemoPass2026!'),role))
        for i,(title,price,category,kind,color) in enumerate(ITEMS,1):
            ad_id=db.execute("INSERT INTO ads(user_id,category_id,city_id,title,description,price,condition,district,contact,status) VALUES(?,?,?,?,?,?,?,?,?,?)",(2,category,1 if i%3 else 2,title,'Демонстрационное объявление для учебного проекта. Вещь в хорошем состоянии. Подробности можно уточнить у продавца. Фактическая продажа не проводится.',price,'new' if i%4==0 else 'used','Сокольники' if i%2 else 'Хамовники','seller@example.test','published')).lastrowid
            filename=f'demo-{i}.webp';illustration(folder/filename,kind,color)
            db.execute('INSERT INTO photos(ad_id,filename,position) VALUES(?,?,0)',(ad_id,filename))
            db.execute("INSERT INTO status_history(ad_id,actor_id,old_status,new_status,reason) VALUES(?,1,NULL,'published','Демонстрационная запись')",(ad_id,))
        for status,title in [('draft','Стол для рабочего уголка'),('pending','Книжный шкаф из дерева'),('rejected','Комплект посуды для дома'),('closed','Кресло для чтения')]:
            cursor=db.execute('INSERT INTO ads(user_id,category_id,city_id,title,description,price,condition,contact,status,rejection_reason) VALUES(2,1,1,?,?,3500,?,?,?,?)',(title,'Демонстрационная запись для проверки состояний объявления и интерфейса личного кабинета.','used','seller@example.test',status,'Уточните состояние и комплектацию товара.' if status=='rejected' else ''))
            db.execute('INSERT INTO status_history(ad_id,actor_id,new_status,reason) VALUES(?,1,?,?)',(cursor.lastrowid,status,'Демонстрационная запись'))
