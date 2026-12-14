(()=>{
const get=id=>document.getElementById(id);
if(get('paste'))get('paste').onclick=async()=>{
 const box=document.querySelector('[name=code]');
 try{box.value=(await navigator.clipboard.readText()).trim();box.focus()}
 catch{box.focus();get('hint').textContent='Pega el código con Ctrl + V.'}
};
if(get('check'))get('checkButton').disabled=false;
if(get('check'))get('check').onsubmit=e=>{
 e.preventDefault();
 const answers=new FormData(e.target);
 get('result').textContent=['curso','proyecto','asistencia'].every(k=>answers.get(k)==='ok')?'Cumples los criterios iniciales. Solicita tu código al investigador.':'No se cumplen todos los criterios de esta convocatoria.';
};
if(!get('raw'))return;
const buttons=[...document.querySelectorAll('[data-code]')], keys=new Map();
let version=0;
function clear(){
 version++;keys.clear();get('codes').value=get('raw').value=get('notice').textContent='';
 buttons.forEach(b=>b.disabled=true)
}
async function link(text){
 clear();const v=version;
 if(!window.crypto?.subtle){get('notice').textContent='Abre el panel en localhost o HTTPS.';return}
 for(const item of text.match(/\b(?:[0-9a-f]{4}-?){3}[0-9a-f]{4}\b/gi)||[]){
 const code=item.toUpperCase().replaceAll('-','');
 const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(code));
 if(v!==version)return;
 const id=Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
 if(buttons.some(b=>b.dataset.code===id))keys.set(id,code.match(/.{4}/g).join('-'));
 }
 buttons.forEach(b=>b.disabled=!keys.has(b.dataset.code));
 get('notice').textContent=keys.size+' de '+buttons.length+' códigos verificados. Usa Copiar código en la fila correspondiente.';
}
get('load').onclick=()=>link(get('raw').value);
get('clear').onclick=clear;
get('codes').onchange=async e=>{if(e.target.files.length)await link(await e.target.files[0].text())};
window.addEventListener('pagehide',clear);
buttons.forEach(b=>b.onclick=async()=>{
 try{await navigator.clipboard.writeText(keys.get(b.dataset.code));get('notice').textContent='Código de '+b.dataset.alias+' copiado.';b.textContent='Copiado ✓';setTimeout(()=>b.textContent='Copiar código',1600)}
 catch{b.textContent='Permite copiar en el navegador'}
});
})();

document.querySelector('form#solicitar-ia')?.addEventListener('submit', event=>{
 const button=event.currentTarget.querySelector('button');
 button.textContent='Consultando a Groq…';
 button.style.pointerEvents='none';
});
