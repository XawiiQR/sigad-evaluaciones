const $=s=>document.querySelector(s),form=$('#work'),pages=[...form.querySelectorAll('article')],boxes=[...form.querySelectorAll('textarea')];
const key='sigad-'+form.elements.version.value, statusBox=$('#status');
let start=Date.now(),sending=false;
function show(){
 document.querySelectorAll('[data-prev]').forEach(el=>{
  el.textContent=boxes[Number(el.dataset.prev)-1].value.trim()||'Aún no respondiste esta pregunta.';
 });
 const n=boxes.filter(b=>b.value.trim()).length;
 $('#count').textContent=n+' de '+boxes.length;
 $('#progress').value=n;
 $('#summary').textContent=n===boxes.length?'Todas las preguntas están respondidas.':(boxes.length-n)+' preguntas sin responder.';
}
$('#agree').onchange=()=>$('#begin').disabled=!$('#agree').checked;
$('#begin').onclick=()=>{
 if(!$('#agree').checked)return;
 start=Date.now();
 try{
 const draft=JSON.parse(sessionStorage.getItem(key));
 if(draft && confirm('Hay un borrador en esta pestaña. ¿Deseas retomarlo?')){
 boxes.forEach((b,n)=>b.value=draft.answers[n]||'');start=draft.start;
 }else sessionStorage.removeItem(key);
 }catch{}
 $('#intro').hidden=true;$('#activity').hidden=false;show();window.scrollTo(0,0);
};
form.oninput=e=>{
 if(e.target.name!=='answer')return;show();
 try{sessionStorage.setItem(key,JSON.stringify({answers:boxes.map(b=>b.value),start}));statusBox.textContent='Borrador en esta pestaña';}
 catch{statusBox.textContent='No cierres la pestaña. No se pudo conservar el borrador.'}
};
form.onsubmit=async e=>{
 e.preventDefault();if(sending)return;
 const blank=boxes.filter(b=>!b.value.trim()).length;
 if(blank===20){statusBox.textContent='La evaluación está vacía.';return}
 if(!form.elements.dni.value.trim()){statusBox.textContent='Ingresa tu DNI para entregar.';return}
 if(blank&&!confirm('Hay '+blank+' preguntas en blanco. ¿Enviar de todos modos?'))return;
 sending=true;form.elements.finish.disabled=true;statusBox.textContent='Guardando en la base de datos…';
 const data=new FormData(form);data.set('consent','v6');data.set('elapsed',Math.floor((Date.now()-start)/1000));
 try{
 const res=await fetch(location.href,{method:'POST',body:data});
 const result=await res.json().catch(()=>({}));
 if(!res.ok||!result.saved){statusBox.textContent=result.error||(res.status===429?'Espera un minuto para reintentar.':'No se confirmó la entrega. Conserva esta pestaña y consulta al investigador.');return}
 try{sessionStorage.removeItem(key)}catch{}
 form.reset();$('#activity').remove();$('#done').hidden=false;window.scrollTo(0,0);
 }catch{statusBox.textContent='Sin confirmación. Revisa la conexión y vuelve a intentar.'}
 finally{sending=false;form.elements.finish.disabled=false}
};

if($('#search')){
 const body=$('tbody'),rows=[...body.rows];
 $('#search').oninput=e=>rows.forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(e.target.value.toLowerCase()));
 document.querySelectorAll('th button').forEach((b,n)=>{let dir=1;b.onclick=()=>{
 rows.sort((a,c)=>dir*a.cells[n].textContent.localeCompare(c.cells[n].textContent,'es',{numeric:true}));
 dir*=-1;body.replaceChildren(...rows);
 }});
}

