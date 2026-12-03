import json
import os
import statistics
import time
from pathlib import Path
from uuid import uuid4
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
SHOTS=ROOT/'docs/screenshots'
SHOTS.mkdir(parents=True,exist_ok=True)
BASE=os.getenv('BASE_URL','http://127.0.0.1:5055')

def run():
    email='browser-'+uuid4().hex[:8]+'@example.test'
    evidence=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.getenv('CHROME_PATH',r'C:\Program Files\Google\Chrome\Application\chrome.exe'),headless=True)
        context=browser.new_context(viewport={'width':1440,'height':1050},locale='ru-RU')
        page=context.new_page();errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        def shot(name):
            page.screenshot(path=str(SHOTS/name),full_page=True)
        page.goto(BASE);page.locator('.card').first.wait_for();shot('01_catalog.png');evidence.append('Каталог загружен')
        page.locator('input[name=q]').fill('КРЕСЛО');page.get_by_role('button',name='Найти',exact=True).click();page.get_by_text('Найдено: 1',exact=True).wait_for();shot('02_search.png');evidence.append('Поиск кириллицей без учёта регистра')
        page.goto(BASE+'/register');page.locator('[name=name]').fill('Участник Проверки');page.locator('[name=email]').fill(email);page.locator('[name=password]').fill('BrowserPass2026!');page.get_by_role('button',name='Зарегистрироваться',exact=True).click();page.wait_for_url('**/cabinet');page.locator('#my-list .empty').wait_for();evidence.append('Регистрация и вход')
        page.goto(BASE+'/ads/new');page.locator('#ad-category option').nth(1).wait_for(state='attached')
        for key,value in {'title':'Рабочий стол для домашнего кабинета','district':'Сокольники','price':'6500','contact':'demo-seller@example.test','description':'Демонстрационный рабочий стол. Состояние хорошее, размеры 120 на 60 см. Объявление создано при проверке учебного проекта.'}.items():page.locator(f'[name={key}]').fill(value)
        page.locator('[name=category_id]').select_option('1');page.locator('[name=city_id]').select_option('1')
        sample=ROOT/'instance/uploads/demo-5.webp';sample2=ROOT/'instance/uploads/demo-1.webp'
        page.locator('[name=photos]').set_input_files([str(sample),str(sample2)]);shot('03_editor.png')
        page.get_by_role('button',name='Сохранить черновик',exact=True).click();page.wait_for_url('**/ads/*');page.locator('#submit-ad').wait_for();ad_id=page.url.rsplit('/',1)[1];shot('04_draft.png');evidence.append('Создан черновик с двумя фотографиями')
        page.locator('#submit-ad').click();page.get_by_text('На проверке',exact=True).first.wait_for();evidence.append('Черновик отправлен на модерацию')
        page.goto(BASE+'/cabinet');page.locator('.record').first.wait_for();shot('05_cabinet.png')
        admin_context=browser.new_context(viewport={'width':1440,'height':1050});admin=admin_context.new_page();admin.goto(BASE+'/login');admin.locator('[name=email]').fill('admin@example.test');admin.locator('[name=password]').fill('DemoPass2026!');admin.get_by_role('button',name='Войти',exact=True).click();admin.wait_for_url('**/admin');admin.locator(f'[data-publish="{ad_id}"]').wait_for();admin.screenshot(path=str(SHOTS/'06_moderation.png'),full_page=True)
        admin.locator(f'[data-publish="{ad_id}"]').click();admin.locator(f'[data-publish="{ad_id}"]').wait_for(state='detached');evidence.append('Администратор опубликовал объявление')
        page.goto(BASE+'/ads/'+ad_id);page.locator('.badge.published').wait_for();shot('07_published.png')
        page.locator('.gallery-thumbs button').nth(1).click();assert page.locator('#main-photo').get_attribute('src')==page.locator('.gallery-thumbs img').nth(1).get_attribute('src');evidence.append('Переключение фотографий')
        buyer_context=browser.new_context(viewport={'width':1440,'height':1050});buyer=buyer_context.new_page();buyer.goto(BASE+'/login');buyer.locator('[name=email]').fill('ivan@example.test');buyer.locator('[name=password]').fill('DemoPass2026!');buyer.get_by_role('button',name='Войти',exact=True).click();buyer.wait_for_url('**/cabinet');buyer.goto(BASE+'/ads/'+ad_id);buyer.locator('#favorite-ad').click();buyer.get_by_role('button',name='Убрать из избранного',exact=True).wait_for();evidence.append('Добавление в избранное')
        buyer.locator('#report-ad').click();buyer.locator('#complaint-form [name=reason]').fill('Демонстрационная жалоба: требуется проверить описание.');buyer.get_by_role('button',name='Отправить жалобу',exact=True).click();buyer.locator('#complaint-dialog').wait_for(state='hidden');evidence.append('Подача жалобы')
        buyer.goto(BASE+'/cabinet');buyer.get_by_role('button',name='Избранное',exact=True).click();buyer.get_by_role('link',name='Рабочий стол для домашнего кабинета',exact=True).wait_for();buyer.screenshot(path=str(SHOTS/'08_favorites.png'),full_page=True)
        admin.reload();admin.locator('[data-resolve]').first.wait_for();admin.screenshot(path=str(SHOTS/'09_complaint.png'),full_page=True)
        admin.once('dialog',lambda dialog:dialog.accept('Демонстрационная проверка завершена, нарушений нет.'));admin.locator('[data-resolve]').first.click();admin.get_by_text('Рассмотрена:',exact=False).wait_for();evidence.append('Рассмотрение жалобы')
        mobile=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,device_scale_factor=1);mp=mobile.new_page();mp.goto(BASE);mp.locator('.card').first.wait_for();assert mp.evaluate('() => document.documentElement.scrollWidth<=innerWidth');mp.screenshot(path=str(SHOTS/'10_mobile.png'),full_page=True);evidence.append('Мобильный каталог без горизонтального переполнения')
        guest=browser.new_page();guest.goto(BASE+'/ads/'+ad_id);guest.get_by_text('Войдите, чтобы увидеть контакты').wait_for();assert 'demo-seller@example.test' not in guest.locator('body').inner_text();evidence.append('Контакты скрыты от гостя')
        page.goto(BASE+'/ads/'+ad_id);page.locator('#close-ad').wait_for();page.once('dialog',lambda dialog:dialog.accept());page.locator('#close-ad').click();page.locator('.badge.closed').wait_for();shot('11_closed.png');evidence.append('Завершение размещения и запись истории')
        assert not errors,errors
        browser.close()
    timings=[]
    for _ in range(50):
        start=time.perf_counter()
        with urlopen(BASE+'/api/ads',timeout=10) as response:assert response.status==200;response.read()
        timings.append((time.perf_counter()-start)*1000)
    report={'browser':'Chromium (Google Chrome), headless','checks':evidence,'page_errors':errors,'performance':{'requests':50,'mean_ms':round(statistics.mean(timings),2),'p95_ms':round(sorted(timings)[47],2),'scope':'Локальный последовательный замер GET /api/ads, демонстрационная БД, без сетевой нагрузки'},'ad_id':ad_id}
    (ROOT/'docs/browser-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':run()
