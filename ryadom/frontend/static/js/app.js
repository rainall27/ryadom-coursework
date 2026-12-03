'use strict';
const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = n => Number(n)===0 ? 'Бесплатно' : Number(n).toLocaleString('ru-RU')+' руб.';
const labels = {draft:'Черновик',pending:'На проверке',published:'Активно',rejected:'Отклонено',closed:'Завершено'};
let csrf = $('meta[name=csrf-token]').content;
let currentUser = null;
function notice(message) { const box=$('#notice');box.textContent=message;box.style.display='block';setTimeout(()=>box.style.display='none',4500); }
async function api(url, method='GET', body=null) {
    const options={method,headers:{'X-CSRF-Token':csrf},credentials:'same-origin'};
    if(body instanceof FormData) options.body=body;
    else if(body!==null) { options.body=JSON.stringify(body);options.headers['Content-Type']='application/json'; }
    const response=await fetch(url,options);
    const result=await response.json();
    if(!response.ok) throw new Error(result.error || 'Не удалось выполнить запрос.');
    return result;
}
async function requireUser() { if(!currentUser) { location.href='/login';return false; } return true; }
function badge(status) { return `<span class="badge ${esc(status)}">${esc(labels[status])}</span>`; }
function card(ad) { return `<a class="card" href="/ads/${ad.id}"><div class="card-image">${ad.photo_id ? `<img src="/media/${ad.photo_id}" alt="${esc(ad.title)}" loading="lazy" width="400" height="300">` : '<span class="empty-photo">Без фото</span>'}</div><div class="card-body"><p class="price">${money(ad.price)}</p><h3>${esc(ad.title)}</h3><div class="card-meta">${esc(ad.city)}${ad.district ? ', '+esc(ad.district):''}<br>${esc(ad.condition==='new'?'Новое':'Бывшее в использовании')}</div></div></a>`; }
function fill(select,items,placeholder) { select.innerHTML=(placeholder?`<option value="">${esc(placeholder)}</option>`:'')+items.map(i=>`<option value="${i.id}">${esc(i.name)}</option>`).join(''); }
async function home() {
    const dict=await api('/api/dictionaries');fill($('#filter-category'),dict.categories,'Все категории');fill($('#filter-city'),dict.cities,'Все города');
    const form=$('#filters');const query=new URLSearchParams(location.search);
    for(const [key,value] of query) if(form.elements[key]) form.elements[key].value=value;
    let requestNumber=0;
    async function load(page=1) {
        const num=++requestNumber;
        const params=new URLSearchParams(new FormData(form));
        for(const key of [...params.keys()]) if(!params.get(key)) params.delete(key);
        params.set('page',page);history.replaceState(null,'','/?'+params);
        try {
            const result=await api('/api/ads?'+params);if(num!==requestNumber)return;
            $('#result-count').textContent='Найдено: '+result.total;
            $('#cards').innerHTML=result.items.length?result.items.map(card).join(''):'<div class="empty">Пока ничего не нашлось. Попробуйте изменить фильтры.</div>';
            $('#pagination').innerHTML='';
            const pages=new Set([1,result.pages,page-1,page,page+1]);
            [...pages].filter(n=>n>0&&n<=result.pages).sort((a,b)=>a-b).forEach(n=>{const button=document.createElement('button');button.textContent=n;button.className=n===page?'selected':'';button.onclick=()=>load(n);$('#pagination').append(button);});
        } catch(error) { notice(error.message); }
    }
    form.onsubmit=event=>{event.preventDefault();load();};$('#reset-filters').onclick=()=>{form.reset();load();};await load(Number(query.get('page'))||1);
}
function authPage(register) {
    $('#auth-form').onsubmit=async event=>{event.preventDefault();const button=$('button',event.target);button.disabled=true;$('#form-error').textContent='';try {const result=await api('/api/auth/'+(register?'register':'login'),'POST',Object.fromEntries(new FormData(event.target)));location.href=result.role==='admin'?'/admin':'/cabinet';}catch(error){$('#form-error').textContent=error.message;}finally{button.disabled=false;}};
}
async function cabinet() {
    if(!await requireUser())return;$('#user-greeting').textContent=currentUser.name+', здесь ваши объявления и сохранённые находки.';
    let tab='all';
    async function load() {
        const result=await api(tab==='favorites'?'/api/me/favorites':'/api/me/ads');const items=tab==='all'||tab==='favorites'?result.items:result.items.filter(a=>a.status===tab);
        $('#my-list').innerHTML=items.length?items.map(a=>`<article class="record"><div>${a.status?badge(a.status):''}<h3><a href="/ads/${a.id}">${esc(a.title)}</a></h3><span>${money(a.price)}</span>${a.rejection_reason?`<p class="error">Причина: ${esc(a.rejection_reason)}</p>`:''}</div><div class="actions"><a class="button" href="/ads/${a.id}">Открыть</a>${a.status&&a.status!=='closed'?`<a href="/ads/${a.id}/edit">Изменить</a>`:''}</div></article>`).join(''):'<div class="empty">Здесь пока нет объявлений.</div>';
    }
    $$('#cabinet-tabs button').forEach(button=>button.onclick=()=>{$$('#cabinet-tabs button').forEach(b=>b.classList.remove('selected'));button.classList.add('selected');tab=button.dataset.tab;load().catch(e=>notice(e.message));});await load();
}
async function editor() {
    if(!await requireUser())return;const id=$('#editor').dataset.id;const form=$('#ad-form');const dict=await api('/api/dictionaries');fill($('#ad-category'),dict.categories,'Выберите категорию');fill($('#ad-city'),dict.cities,'Выберите город');let version;
    if(id){const ad=await api('/api/ads/'+id);if(ad.user_id!==currentUser.id)throw new Error('Вы не можете редактировать это объявление.');version=ad.version;for(const [key,value] of Object.entries(ad))if(form.elements[key]&&key!=='photos')form.elements[key].value=value;$('#photo-preview').innerHTML=ad.photos.map(p=>`<img src="/media/${p.id}" alt="Текущая фотография">`).join('');}
    let previewURLs=[];
    form.elements.photos.onchange=()=>{previewURLs.forEach(URL.revokeObjectURL);previewURLs=[];const files=[...form.elements.photos.files];if(files.length>5){$('#form-error').textContent='Не более 5 фотографий.';form.elements.photos.value='';return;}$('#photo-preview').innerHTML='';for(const file of files){const url=URL.createObjectURL(file);previewURLs.push(url);const img=document.createElement('img');img.src=url;img.alt='Предпросмотр фотографии';$('#photo-preview').append(img);}};
    form.onsubmit=async event=>{event.preventDefault();const button=$('button',form);button.disabled=true;$('#form-error').textContent='';try{const body=new FormData(form);if(id)body.set('version',version);const result=await api('/api/ads'+(id?'/'+id:''),id?'PUT':'POST',body);location.href='/ads/'+(id||result.id);}catch(error){$('#form-error').textContent=error.message;}finally{button.disabled=false;}};
}
async function detail() {
    const id=$('#detail').dataset.id;
    async function load() {
        const ad=await api('/api/ads/'+id);const own=currentUser&&currentUser.id===ad.user_id;const admin=currentUser&&currentUser.role==='admin';
        $('#ad-content').innerHTML=`<div class="detail-layout"><div><div class="gallery">${ad.photos.length?`<img id="main-photo" class="gallery-main" src="/media/${ad.photos[0].id}" alt="${esc(ad.title)}"><div class="gallery-thumbs">${ad.photos.map(p=>`<button data-photo="${p.id}" aria-label="Открыть фотографию ${p.position+1}"><img src="/media/${p.id}" alt="Фото ${p.position+1}"></button>`).join('')}</div>`:'<div class="gallery-main empty">Фотографии не добавлены</div>'}</div><div class="detail-description">${esc(ad.description)}</div></div><div class="detail-info">${badge(ad.status)}<p class="muted">${esc(ad.category)} / ${esc(ad.city)}</p><h1>${esc(ad.title)}</h1><p class="price">${money(ad.price)}</p><p>${esc(ad.city)}${ad.district?', '+esc(ad.district):''}<br>Состояние: ${ad.condition==='new'?'новое':'бывшее в использовании'}</p><p>Продавец: ${esc(ad.seller)}</p><div class="contact">${ad.contact?esc(ad.contact):'<a href="/login">Войдите, чтобы увидеть контакты</a>'}</div>${ad.rejection_reason?`<p class="error">Причина отклонения: ${esc(ad.rejection_reason)}</p>`:''}<div class="actions">${own?`${ad.status!=='closed'?`<a class="button" href="/ads/${id}/edit">Редактировать</a>`:''}${['draft','rejected'].includes(ad.status)?'<button id="submit-ad" class="primary">На проверку</button>':''}${ad.status==='published'?'<button id="close-ad">Завершить</button>':''}<button id="delete-ad" class="quiet">Удалить</button>`:ad.status==='published'?`<button id="favorite-ad">${ad.favorite?'Убрать из избранного':'В избранное'}</button><button id="report-ad" class="quiet">Пожаловаться</button>`:''}</div>${admin&&ad.status==='published'?'<button id="hide-ad" class="quiet">Снять с публикации</button>':''}</div></div>${ad.history.length?`<section class="panel"><h2>История объявления</h2><ol class="history">${ad.history.map(h=>`<li>${esc(h.created_at)} - ${esc(labels[h.new_status])}. ${esc(h.actor||'Пользователь удалён')}${h.reason?': '+esc(h.reason):''}</li>`).join('')}</ol></section>`:''}`;
        $$('[data-photo]').forEach(b=>b.onclick=()=>$('#main-photo').src='/media/'+b.dataset.photo);
        const bind=(selector,fn)=>{if($(selector))$(selector).onclick=()=>fn().catch(e=>notice(e.message));};
        bind('#submit-ad',async()=>{await api('/api/ads/'+id+'/submit','POST',{});await load();});
        bind('#close-ad',async()=>{if(confirm('Завершить размещение? Редактирование станет недоступно.')){await api('/api/ads/'+id+'/close','POST',{});await load();}});
        bind('#delete-ad',async()=>{if(confirm('Удалить объявление и его фотографии?')){await api('/api/ads/'+id,'DELETE');location.href='/cabinet';}});
        bind('#favorite-ad',async()=>{if(await requireUser()){await api('/api/ads/'+id+'/favorite','POST',{});await load();}});
        bind('#report-ad',async()=>{if(await requireUser())$('#complaint-dialog').showModal();});
        bind('#hide-ad',async()=>{const reason=prompt('Причина снятия с публикации (от 10 символов):');if(reason){await api('/api/admin/ads/'+id+'/decision','POST',{action:'rejected',reason,version:ad.version});await load();}});
    }
    $('#cancel-complaint').onclick=()=>$('#complaint-dialog').close();
    $('#complaint-form').onsubmit=async event=>{event.preventDefault();try{await api('/api/ads/'+id+'/complaints','POST',Object.fromEntries(new FormData(event.target)));$('#complaint-dialog').close();notice('Жалоба отправлена модератору.');}catch(error){$('#complaint-error').textContent=error.message;}};await load();
}
async function adminPage() {
    async function load(){const result=await api('/api/admin/overview');$('#admin-stats').innerHTML=Object.entries(result.stats).map(([s,n])=>`<div class="stat"><strong>${n}</strong><span>${labels[s]}</span></div>`).join('');$('#moderation-queue').innerHTML=result.queue.length?result.queue.map(a=>`<article class="record"><div><h3><a href="/ads/${a.id}">${esc(a.title)}</a></h3><span class="muted">${esc(a.seller)}</span></div><div class="actions"><a href="/ads/${a.id}" class="button">Проверить</a><button class="primary" data-publish="${a.id}" data-version="${a.version}">Опубликовать</button><button data-reject="${a.id}" data-version="${a.version}">Отклонить</button></div></article>`).join(''):'<div class="empty">Очередь пуста. Всё проверено.</div>';
        $('#complaints').innerHTML=result.complaints.length?result.complaints.map(c=>`<article class="record"><div><h3><a href="/ads/${c.ad_id}">${esc(c.title)}</a></h3><p>${esc(c.reason)}</p><span class="muted">${c.status==='open'?'Ожидает решения':'Рассмотрена: '+esc(c.resolution)}</span></div>${c.status==='open'?`<button data-resolve="${c.id}">Записать решение</button>`:''}</article>`).join(''):'<div class="empty">Жалоб пока нет.</div>';
        $$('[data-publish],[data-reject]').forEach(button=>button.onclick=async()=>{const action=button.dataset.publish?'published':'rejected';const id=button.dataset.publish||button.dataset.reject;const reason=action==='rejected'?prompt('Причина отклонения (10-1000 символов):'):'';if(reason===null)return;try{await api('/api/admin/ads/'+id+'/decision','POST',{action,reason,version:button.dataset.version});await load();}catch(error){notice(error.message);}});
        $$('[data-resolve]').forEach(button=>button.onclick=async()=>{const resolution=prompt('Опишите решение по жалобе (10-1000 символов):');if(resolution===null)return;try{await api('/api/admin/complaints/'+button.dataset.resolve+'/resolve','POST',{resolution});await load();}catch(error){notice(error.message);}});
    }await load();
}
async function main(){const state=await api('/api/session');csrf=state.csrf;currentUser=state.user;if($('#logout'))$('#logout').onclick=async()=>{try{await api('/api/auth/logout','POST',{});location.href='/';}catch(error){notice(error.message);}};const page=document.body.dataset.page;const handlers={home,login:()=>authPage(false),register:()=>authPage(true),cabinet,editor,detail,admin:adminPage};if(handlers[page])await handlers[page]();}
main().catch(error=>{notice(error.message);if($('#ad-content'))$('#ad-content').textContent=error.message;});
