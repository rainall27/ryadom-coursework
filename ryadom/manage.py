import argparse
import os
from backend import create_app
from backend.db import migrate
from backend.seed import seed

def main():
    parser=argparse.ArgumentParser(description='Управление учебным сервисом Рядом')
    parser.add_argument('command',choices=['migrate','seed','run','serve'])
    parser.add_argument('--port',type=int,default=5055)
    args=parser.parse_args()
    app=create_app()
    with app.app_context():
        migrate()
        if args.command=='seed':
            seed()
            print('Демонстрационные аккаунты: admin@example.test, anna@example.test, ivan@example.test')
            print('Пароль для локальной демонстрации: DemoPass2026!')
    if args.command=='run':
        app.run(host='127.0.0.1',port=args.port,debug=False)
    if args.command=='serve':
        if not os.environ.get('SECRET_KEY') or len(os.environ['SECRET_KEY'])<32:
            raise SystemExit('Для serve задайте SECRET_KEY длиной не менее 32 символов.')
        from waitress import serve
        serve(app,host='127.0.0.1',port=args.port,threads=4)

if __name__=='__main__':
    main()
