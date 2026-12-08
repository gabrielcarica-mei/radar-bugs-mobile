const DATA_URL = "./data/latest.json";
const $ = id => document.getElementById(id);
function dateLabel(v){if(!v)return "—";const d=new Date(v);return isNaN(d)?"—":d.toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"});}
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function render(data){
  $("count").textContent=data.candidate_count??0;
  $("updated").textContent=dateLabel(data.updated_at);
  $("status").textContent=`Orçamento: R$ ${Number(data.budget_brl||500).toFixed(2).replace(".",",")}`;
  const offers=data.candidates||[];
  $("offers").innerHTML=offers.length?offers.map(o=>`
    <article class="offer">
      <div style="margin-bottom:9px"><span class="tag">CANDIDATO · NÃO CONFIRMADO</span></div>
      <h3>${esc(o.title)}</h3>
      <div class="price-line"><span class="price">R$ ${Number(o.price).toFixed(2).replace(".",",")}</span><span class="drop">−${esc(o.drop_pct)}% vs. histórico</span></div>
      <div class="meta">Mediana observada: R$ ${Number(o.baseline).toFixed(2).replace(".",",")} · ${esc(o.history_days)} dias de histórico<br>${esc(o.store||"Loja não identificada")} ${o.seller?"· vendedor: "+esc(o.seller):""}<br>Fonte: ${esc(o.source)} · visto: ${dateLabel(o.observed_at)}<br>${esc(o.status)}</div>
      <a href="${esc(o.url)}" target="_blank" rel="noopener noreferrer">Ver oferta ↗</a>
    </article>`).join(""):`<div class="empty">Nenhum candidato passou pelo filtro rigoroso. Isso é preferível a alertar promoções comuns ou preços sem histórico suficiente.</div>`;
  $("sources").innerHTML=(data.sources||[]).map(s=>`<div class="source"><span>${esc(s.name)}</span><b class="${s.status==="ok"?"ok":"error"}">${s.status==="ok"?"OK · "+(s.items??0):"Falha"}</b></div>`).join("");
}
async function load(){
  $("status").textContent="Atualizando…";
  try{const r=await fetch(DATA_URL+"?t="+Date.now(),{cache:"no-store"});if(!r.ok)throw Error("Dados ainda não publicados");render(await r.json());}
  catch(e){$("status").textContent="Sem conexão com o painel";$("offers").innerHTML=`<div class="empty">${esc(e.message)}. Tente novamente quando houver conexão.</div>`;}
}
$("refresh").addEventListener("click",load);
load();
if("serviceWorker" in navigator) window.addEventListener("load",()=>navigator.serviceWorker.register("./sw.js").catch(()=>{}));
