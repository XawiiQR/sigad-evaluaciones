const $=s=>document.querySelector(s),form=$('#work'),pages=[...form.querySelectorAll('article')],boxes=[...form.querySelectorAll('textarea')];
const key='sigad-'+form.elements.version.value, statusBox=$('#status');
let i=0,start=Date.now(),sending=false;
function show(){
 const last=i===boxes.length;
 pages.forEach((p,n)=>p.hidden=n!==i);
 $('#prev').disabled=!i; $('#next').hidden=last; form.elements.finish.hidden=!last;
 $('#summary').textContent=boxes.filter(b=>b.value.trim()).length+' de 20 preguntas respondidas. Puedes volver para revisar.';
 statusBox.textContent='';
 if(last)form.elements.code.focus();
}
$('#agree').onchange=()=>$('#begin').disabled=!$('#agree').checked;
$('#begin').onclick=()=>{
 if(!$('#agree').checked)return;
 start=Date.now();
 try{
 const draft=JSON.parse(sessionStorage.getItem(key));
 if(draft && confirm('Hay un borrador en esta pestaña. ¿Deseas retomarlo?')){
 boxes.forEach((b,n)=>b.value=draft.answers[n]||'');start=draft.start;i=draft.i;
 }else sessionStorage.removeItem(key);
 }catch{}
 $('#intro').hidden=true;$('#activity').hidden=false;show();
};
form.oninput=e=>{
 if(e.target.name!=='answer')return;
 try{sessionStorage.setItem(key,JSON.stringify({answers:boxes.map(b=>b.value),i,start}));statusBox.textContent='Borrador en esta pestaña';}
 catch{statusBox.textContent='No cierres la pestaña. No se pudo conservar el borrador.'}
};
$('#prev').onclick=()=>{if(!sending&&i>0){i--;show()}};
$('#next').onclick=()=>{if(i<boxes.length){i++;show()}};
form.onsubmit=async e=>{
 e.preventDefault();if(sending||i!==boxes.length)return;
 const blank=boxes.filter(b=>!b.value.trim()).length;
 if(blank===20){statusBox.textContent='La evaluación está vacía.';return}
 if(!form.elements.code.value.trim()){statusBox.textContent='Ingresa tu código para entregar.';return}
 if(blank&&!confirm('Hay '+blank+' preguntas en blanco. ¿Enviar de todos modos?'))return;
 sending=true;form.elements.finish.disabled=true;statusBox.textContent='Guardando en la base de datos…';
 const data=new FormData(form);data.set('consent','v2');data.set('elapsed',Math.floor((Date.now()-start)/1000));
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

