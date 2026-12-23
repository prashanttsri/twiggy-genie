const el=id=>document.getElementById(id);
let token=sessionStorage.getItem("twiggy")||"",busy=false;
async function api(path,method="GET",data){
  const response=await fetch("/api/"+path,{method,headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:data?JSON.stringify(data):undefined});
  if(!response.ok)throw Error((await response.json()).detail||"Request failed");
  return response;
}
function item(parent,tag,text){const node=document.createElement(tag);node.textContent=text;parent.append(node);return node}
function showCart(cart){const panel=el("cart");panel.replaceChildren();for(const line of cart.items)item(panel,"p",line.quantity+" × "+line.name+" · ₹"+line.quantity*line.price);item(panel,"p",cart.items.length?"Total ₹"+cart.total+" · "+cart.eta+" min":"Your cart is empty.")}
async function enter(){const p=await(await api("profile")).json();showCart(await(await api("cart")).json());el("summary").textContent=[p.city,p.diet,"₹"+p.budget+" budget",...p.allergens].join(" · ");el("entry").hidden=true;el("desk").hidden=false;el("logout").hidden=false}
async function auth(login){try{const d=Object.fromEntries(new FormData(el("auth")));const body={email:d.email,password:d.password};if(!login)body.profile={city:d.city,diet:d.diet,address:d.address,budget:+d.budget,allergens:d.allergens.split(",").map(x=>x.trim()).filter(Boolean)};token=(await(await api(login?"login":"signup","POST",body)).json()).token;sessionStorage.setItem("twiggy",token);await enter()}catch(e){el("notice").textContent=e.message}}
el("auth").onsubmit=e=>{e.preventDefault();auth(false)};el("login").onclick=()=>auth(true);el("logout").onclick=()=>{sessionStorage.removeItem("twiggy");location.reload()};
async function send(text){if(busy||!text.trim())return;busy=true;el("composer").querySelector("button").disabled=true;el("message").value="";item(el("thread"),"article",text).className="user";const box=item(el("thread"),"article","");const details=item(box,"details","");item(details,"summary","Tool activity");const answer=item(box,"p","");try{const response=await api("chat","POST",{message:text});const reader=response.body.pipeThrough(new TextDecoderStream()).getReader();let buf="";while(true){const chunk=await reader.read();if(chunk.done)break;buf+=chunk.value;const lines=buf.split("\n");buf=lines.pop();for(const line of lines){const event=JSON.parse(line);if(event.tool)item(details,"div",event.tool);if(event.delta)answer.textContent+=event.delta;if(event.cart)showCart(event.cart);if(event.error)answer.textContent=event.error}box.scrollIntoView({block:"nearest"})}}catch(e){answer.textContent=e.message}finally{busy=false;el("composer").querySelector("button").disabled=false}}
el("composer").onsubmit=e=>{e.preventDefault();send(el("message").value)};el("preview").onclick=()=>send("preview");if(token)enter().catch(()=>sessionStorage.removeItem("twiggy"));

el("editProfile").onclick=async()=>{
  if(busy)return;
  const form=el("auth");
  try{
    const profile=await(await api("profile")).json();
    for(const [name,value] of Object.entries(profile)){
      form.elements[name].value=Array.isArray(value)?value.join(", "):value;
    }
    for(const name of ["email","password"]){
      form.elements[name].disabled=true;
      form.elements[name].parentElement.hidden=true;
    }
    el("login").hidden=true;
    el("entry").querySelector("h1").textContent="Delivery profile";
    el("entry").querySelector("p").textContent="Saving your preferences clears the current cart and preview.";
    form.querySelector("button").textContent="Save and clear cart";
    el("desk").hidden=true;
    el("entry").hidden=false;
    form.onsubmit=async event=>{
      event.preventDefault();
      const data=Object.fromEntries(new FormData(form));
      data.budget=Number(data.budget);
      data.allergens=data.allergens.split(",").map(x=>x.trim()).filter(Boolean);
      try{
        await api("profile","PUT",data);
        el("thread").replaceChildren();
        await enter();
      }catch(error){el("notice").textContent=error.message}
    };
  }catch(error){item(el("thread"),"article",error.message)}
};
