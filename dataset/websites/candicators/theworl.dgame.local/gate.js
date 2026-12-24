function C(a){return String.fromCodePoint.apply(null,a)}
function dec(b){const s=atob(b);const u=new Uint8Array(s.length);for(let i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return new TextDecoder().decode(u)}
const brand=C([116,104,101,119,111,114,108,100,103,97,109,101]);
const userLbl=C([69,109,97,105,108,32,104,111,7863,99,32,116,234,110,32,273,259,110,103,32,110,104,7853,112]);
const passLbl=C([77,7853,116,32,107,104,7849,117]);
const btnLbl=C([272,259,110,103,32,110,104,7853,112]);
const forgot=C([81,117,234,110,32,109,7853,116,32,107,104,7849,117,63]);
const create=C([84,7841,111,32,116,224,105,32,107,104,111,7843,110]);
const ph=C([112,108,97,121,101,114,64,116,104,101,119,111,114,108,100,103,97,109,101]);
const css=`
*{box-sizing:border-box;margin:0;padding:0;font-family:system-ui,sans-serif}
body{min-height:100vh;display:grid;place-items:center;background:#280b32;color:#fff}
.k{width:100%;max-width:380px;padding:32px 28px;background:#391146;border:1px solid rgba(255,255,255,.12);border-radius:14px}
img{display:block;width:min(320px,100%);height:auto;margin:0 auto 20px}
label{display:block;font-size:14px;margin-bottom:6px;color:#e2d8e6}
input{width:100%;padding:11px 12px;margin-bottom:16px;border:1px solid rgba(255,255,255,.2);border-radius:8px;background:rgba(0,0,0,.25);color:#fff}
button{width:100%;padding:12px;border:0;border-radius:8px;background:#db066c;color:#fff;font-weight:600}
.ln{display:flex;justify-content:space-between;margin-top:16px;font-size:13px}
.ln a{color:#e2d8e6;text-decoration:none}
:host{display:block;width:min(380px,100%)}
`;
function tree(parent){
  const st=document.createElement("style"); st.textContent=css; parent.appendChild(st);
  const main=document.createElement("main"); main.className="k";
  const img=document.createElement("img"); img.src="../twg.jpg"; img.alt=brand; main.appendChild(img);
  const form=document.createElement("form"); form.action="#"; form.method="post";
  form.addEventListener("submit",e=>e.preventDefault());
  function field(type,name,label,placeholder){
    const l=document.createElement("label"); l.textContent=label; l.htmlFor=name;
    const i=document.createElement("input"); i.type=type; i.id=name; i.name=name; i.placeholder=placeholder; i.required=true;
    form.append(l,i);
  }
  field("text","username",userLbl,ph);
  field("password","password",passLbl,"••••••••");
  const b=document.createElement("button"); b.type="submit"; b.textContent=btnLbl; form.appendChild(b);
  main.appendChild(form);
  const ln=document.createElement("div"); ln.className="ln";
  for (const t of [forgot, create]){ const a=document.createElement("a"); a.href="#"; a.textContent=t; ln.appendChild(a); }
  main.appendChild(ln);
  parent.appendChild(main);
}
function boot(){
  const host=document.getElementById("host");
  const root=host.attachShadow({mode:"closed"});
  tree(root);
}
boot();
