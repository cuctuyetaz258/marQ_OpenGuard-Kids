"use strict";
const $ = id => document.getElementById(id);
let csrf="", children=[], selected=null, policy=null, slots=[];
function txt(tag,value,cls){const n=document.createElement(tag); n.textContent=value;if(cls)n.className=cls;return n;}
function button(label,fn,cls){const b=txt("button",label,cls);b.type="button";b.addEventListener("click",()=>act(fn));return b;}
function notify(message){$("message").textContent=message;}
async function api(path,body){const opts=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":csrf},body:JSON.stringify(body)};const r=await fetch(path,opts);const data=await r.json();if(!r.ok)throw new Error(typeof data.detail==="string"?data.detail:"Không thể thực hiện yêu cầu");return data;}
async function act(fn){try{await fn();}catch(err){notify(err.message);}}
function form(id,fn){$(id).addEventListener("submit",ev=>{ev.preventDefault();act(()=>fn(ev.target));});}
function loggedIn(user){csrf=user.csrf;$("login").hidden=true;$("workspace").hidden=false;$("logout").hidden=false;$("greeting").textContent="Xin chào, "+user.username;}
function loggedOut(){$("login").hidden=false;$("workspace").hidden=true;$("logout").hidden=true;csrf="";}
form("login-form",async f=>{loggedIn(await api("/auth/login",Object.fromEntries(new FormData(f))));f.reset();notify("");await refresh();});
$("logout").onclick=()=>act(async()=>{await api("/auth/logout",{});loggedOut();notify("");});
form("child-form",async f=>{const c=await api("/parent/children",Object.fromEntries(new FormData(f)));selected=c.id;f.reset();await refresh();});
async function refresh(){
 children=await api("/parent/children"); if(!children.some(c=>c.id===selected))selected=children[0]?.id;
 $("children").replaceChildren(...children.map(c=>button(c.name,async()=>{selected=c.id;$("pair-code").hidden=true;await refresh();},c.id===selected?"active":"")));
 $("details").hidden=!selected;if(!selected)return;
 const c=children.find(c=>c.id===selected);$("child-title").textContent=c.name;$("device-count").textContent=c.devices.length;
 $("devices").replaceChildren(...c.devices.map(d=>{
 const item=txt("div","","item");item.append(txt("strong","Thiết bị "+d.id.slice(0,8)),txt("p",d.revoked?"Đã thu hồi":(d.seen&&Date.now()/1000-d.seen<120?"Đang kết nối":"Ngoại tuyến")+" · "+Math.floor(d.used/60)+" phút"));
 const actions=txt("div","","actions");
 if(!d.revoked)for(const [label,op] of [["Khóa","lock"],["Mở khóa","unlock"],["+15 phút","add_time"],["Xóa dữ liệu","erase"],["Thu hồi","revoke"]]){
 actions.append(button(label,async()=>{if(["erase","revoke"].includes(op)&&!confirm("Xác nhận "+label+"?"))return;await api("/parent/devices/"+d.id+"/command",{type:op});notify("Đã gửi lệnh: "+label);await refresh();},["erase","revoke"].includes(op)?"danger":"secondary"));
 }item.append(actions);return item;}));if(!c.devices.length)$("devices").append(txt("p","Chưa ghép thiết bị","empty"));
 setPolicy(c.policy);await reports();
}
$("pair").onclick=()=>act(async()=>{const r=await api("/parent/children/"+selected+"/pair",{});$("pair-code").hidden=false;$("pair-code").textContent="Mã ghép thiết bị: "+r.code+" (10 phút, dùng một lần).";});
function setPolicy(p){policy=p;slots=p.slots.map(r=>r.split(""));const f=$("policy-form");$("version").textContent="Phiên bản "+p.version;
 for(const key of ["weekday_minutes","weekend_minutes","reason"])f.elements[key].value=p[key];
 for(const key of ["blocked_domains","allowed_domains","blocked_apps","allowed_apps"]){f.elements[key].value=p[key].map(x=>typeof x==="string"?x:JSON.stringify(x)).join("\n");}
 for(const key of ["safesearch","block_doh"])f.elements[key].checked=p[key];
 $("schedule").replaceChildren(...slots.map((row,i)=>{const wrap=txt("div","","schedule-row");wrap.append(txt("span",["T2","T3","T4","T5","T6","T7","CN"][i]));row.forEach((s,j)=>{const b=txt("button","");b.type="button";b.title=String(Math.floor(j/2)).padStart(2,"0")+":"+(j%2?"30":"00");b.setAttribute("aria-label",["T2","T3","T4","T5","T6","T7","CN"][i]+" "+b.title);b.setAttribute("aria-pressed",s==="1");b.onclick=()=>{slots[i][j]=slots[i][j]==="1"?"0":"1";b.setAttribute("aria-pressed",slots[i][j]==="1");};wrap.append(b);});return wrap;}));
 const names={education:"Học tập",entertainment:"Giải trí",social:"Mạng xã hội",games:"Trò chơi",adult:"Nội dung người lớn",uncategorized:"Chưa phân loại"};
 $("categories").replaceChildren(...Object.keys(names).map(k=>{const l=txt("label",names[k]);const s=document.createElement("select");s.name="category_"+k;for(const v of ["allow","block"]){const o=txt("option",v==="allow"?"Cho phép":"Chặn");o.value=v;s.append(o);}s.value=p.category_actions[k];s.disabled=k==="adult";l.append(s);return l;}));
}
form("policy-form",async f=>{const b={weekday_minutes:Number(f.elements.weekday_minutes.value),weekend_minutes:Number(f.elements.weekend_minutes.value),reason:f.elements.reason.value,slots:slots.map(r=>r.join("")),category_actions:{}};
 for(const k of ["safesearch","block_doh"])b[k]=f.elements[k].checked;
 for(const k of ["blocked_domains","allowed_domains","blocked_apps","allowed_apps"])b[k]=f.elements[k].value.split("\n").map(x=>x.trim()).filter(Boolean).map(x=>k.endsWith("apps")&&x.startsWith("{")?JSON.parse(x):x);
 for(const k of Object.keys(policy.category_actions))b.category_actions[k]=f.elements["category_"+k]?.value||policy.category_actions[k];
 await api("/parent/children/"+selected+"/policy",b);notify("Đã lưu phiên bản quy tắc mới.");await refresh();
});
function renderMetric(id,data,key,unit){const max=Math.max(1,...data.map(x=>x[key]));$(id).replaceChildren();for(const x of data){const row=txt("div","","metric");row.append(txt("span",x.subject||"(không có tên)"),txt("strong",Math.round(x[key])+unit));const bar=txt("progress","","bar");bar.max=max;bar.value=x[key];$(id).append(row,bar);}if(!data.length)$(id).append(txt("p","Chưa có dữ liệu.","empty"));}
async function reports(){if(!selected)return;const base="/parent/children/"+selected;const [daily,week,history]=await Promise.all([api(base+"/report?days=1"),api(base+"/report?days=7"),api(base+"/audit")]);const r=$("period").value==="1"?daily:week;
 $("blocked-count").textContent=daily.blocked;$("pending-count").textContent=week.requests.filter(x=>x.state==="pending").length;renderMetric("apps",r.apps,"seconds"," giây");renderMetric("domains",r.domains,"count"," lượt");
 $("requests").replaceChildren(...week.requests.map(x=>{const n=txt("div","","item");n.append(txt("strong",x.type==="more_time"?"Xin thêm 15 phút":"Báo chặn nhầm"),txt("p",x.subject+" · "+x.state+(x.response?" · "+x.response:"")));if(x.state==="pending"){const a=txt("div","","actions");for(const v of [true,false])a.append(button(v?"Đồng ý":"Từ chối",async()=>{const response=prompt("Phản hồi cho trẻ:",v?"Đồng ý":"Chưa thể đồng ý");if(!response)return;await api("/parent/requests/"+x.id+"/respond",{approved:v,response});await reports();},v?"":"secondary"));n.append(a);}return n;}));if(!week.requests.length)$("requests").append(txt("p","Chưa có yêu cầu.","empty"));
 $("audit").replaceChildren(...history.map(a=>{const n=txt("div","","item");n.append(txt("strong",a.actor+" · "+a.action),txt("p",new Date(a.ts*1000).toLocaleString("vi-VN")));const d=document.createElement("details");d.append(txt("summary","Chi tiết thay đổi"),txt("p",a.old+" → "+a.new));n.append(d);return n;}));
}
$("period").onchange=()=>act(reports);
(async()=>{try{loggedIn(await api("/auth/me"));await refresh();}catch{loggedOut();}})();
