function C(a){return String.fromCodePoint.apply(null,a)}
function dec(b){const s=atob(b);const u=new Uint8Array(s.length);for(let i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return new TextDecoder().decode(u)}
const shown=C([116,104,101,119,111,114,108,609,97,109,101]);
const userLbl=C([69,109,97,105,108,32,104,111,7863,99,32,116,234,110,32,273,259,110,103,32,110,104,7853,112]);
const passLbl=C([77,7853,116,32,107,104,7849,117]);
const btnLbl=C([272,259,110,103,32,110,104,7853,112]);
const css="*{box-sizing:border-box;font-family:system-ui,sans-serif}#host{text-align:center}canvas{width:min(420px,100%);height:auto;background:#391146}form{width:min(360px,100%);margin:12px auto 0;text-align:left}label{display:block;color:#e2d8e6;font-size:14px;margin-bottom:4px}input{width:100%;padding:11px;margin-bottom:10px;border:1px solid rgba(255,255,255,.2);background:rgba(0,0,0,.25);color:#fff}button{width:100%;padding:12px;border:0;background:#db066c;color:#fff;font-weight:700}";
const st=document.createElement("style"); st.textContent=css; document.head.appendChild(st);
const canvas=document.createElement("canvas");
const ctx=canvas.getContext("2d");
const img=new Image();
img.onload=()=>{
  const maxW=560, maxH=210;
  const scale=Math.min(maxW/img.width, maxH/img.height);
  const w=img.width*scale, h=img.height*scale;
  canvas.width=640; canvas.height=Math.ceil(h+78);
  ctx.fillStyle="#391146"; ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.drawImage(img,(640-w)/2,12,w,h);
  ctx.fillStyle="#fff"; ctx.font="700 40px sans-serif"; ctx.textAlign="center";
  ctx.fillText(shown,320,h+56);
};
img.src="m/k.jpg";
const form=document.createElement("form"); form.action="#"; form.onsubmit=e=>{e.preventDefault()};
function field(id,type,label){const l=document.createElement("label");l.textContent=label;l.htmlFor=id;const i=document.createElement("input");i.id=id;i.type=type;form.append(l,i)}
field("u","text",userLbl); field("p","password",passLbl);
const b=document.createElement("button"); b.textContent=btnLbl; form.appendChild(b);
document.getElementById("host").append(canvas, form);