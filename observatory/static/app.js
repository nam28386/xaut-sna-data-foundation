const by = id => document.getElementById(id);
const scope = by("scope"), scale = by("scale"), slider = by("cursor"), host = by("content");
const workspaces = [
  ["health","Kiểm tra dữ liệu","◈",[]],["overview","Tổng quan thị trường","⌁",["M01","M02","M03"]],
  ["price","Giá và khối lượng","▥",["M01"]],["flow","Dòng khớp lệnh","⇄",["M02"]],
  ["book","Sổ lệnh và thanh khoản","▤",["M03","M04","M05"]],["impact","Tác động và phục hồi","↳",["M06","M07"]],
  ["wave","Vòng đời sóng","∿",["M08"]],["futures","Bối cảnh futures","◇",["M10"]],
  ["options","Bối cảnh quyền chọn","◉",["M12"]],["cross","Quan sát liên sàn","↔",["M11"]],
  ["families","18 họ SNA","⊞",[]],["library","Case Library và replay","▣",[]],
];
const plots = {
  price:[["Nến đã đóng","M01",["close"],true],["Khối lượng","M01",["volume"]],["VSA thử nghiệm","M01",["relative_volume","relative_range","effort_result"]]],
  flow:[["Dòng khớp có dấu","M02",["buy_volume","sell_volume","signed_volume"]],["CVD","M02",["cvd"]]],
  book:[["Spread BBO","M03",["spread_bps"]],["Độ sâu có phạm vi","M04",["bid_depth","ask_depth"]],
    ["OFI","M04",["ofi"]],["Suy giảm và bù lượng","M05",["depletion","replenishment"]]],
  impact:[["Đáp ứng giá","M06",["mid_displacement","impact_efficiency"]],
    ["Phục hồi","M07",["recovery_completeness","spread_normalization_seconds"]]],
  wave:[["Dịch chuyển và pullback","M08",["displacement","pullback_depth","maturity"]]],
  futures:[["Mark / index","M10",["mark","index"]],["Funding và OI","M10",["funding","open_interest"]]],
  options:[["IV quan sát","M12",["bid_iv","ask_iv","mark_iv"]],["Báo giá và OI","M12",["quoted_spread","open_interest"]]],
  cross:[["Chênh lệch quan sát","M11",["cross_spread_bps"]],["Độ lệch nhận","M11",["receive_delta_seconds","relative_return"]]]
};
const labels={close:"Giá đóng",volume:"Khối lượng",cvd:"CVD",spread_bps:"Spread (bps)",relative_range:"Range tương đối",
  relative_volume:"Volume tương đối",ofi:"OFI",flow_imbalance:"Mất cân bằng flow",buy_volume:"BUY taker",
  sell_volume:"SELL taker",depletion:"Giảm lượng",replenishment:"Bù lượng"};
const stateLabels={price:"Cấu trúc giá",flow:"Dòng khớp có dấu",liquidity:"Thanh khoản",impact:"Tác động",
  volatility:"Biến động",auction:"Đấu giá",cross_venue:"Liên sàn",futures:"Futures",options:"Quyền chọn",quality:"Chất lượng"};
const colors=["#edc879","#51d3a6","#69bded","#ef8292"];
const filters={};
let manifest,registry,view="overview",timer,sequence=0,exact=null,diagnosticsByScale=false,showFollowup=false;
const dataset=by("dataset"),venue=by("venue"),instrument=by("instrument");
const decimal = v => v==null||!Number.isFinite(Number(v))?null:Number(v);
const fmt = v => decimal(v)==null?"—":new Intl.NumberFormat("vi",{maximumFractionDigits:4}).format(Number(v));
const utc = v => v?new Intl.DateTimeFormat("vi-VN",{timeZone:"UTC",dateStyle:"short",timeStyle:"medium"})
  .format(Number(BigInt(v)/1000000n))+" UTC":"—";
function element(tag,text,className){
  const n=document.createElement(tag);
  if(text!=null)n.textContent=text;
  if(className)n.className=className;
  return n;
}
function section(title,note){
  const card=element("section",null,"panel"), h=element("div",null,"panel-head");
  h.append(element("h2",title));if(note)h.append(element("small",note));card.append(h);return card;
}
function none(text="Chưa có dữ liệu đủ điều kiện tại con trỏ này."){return element("div",text,"message");}
function table(headers,rows){
  const box=element("div",null,"table-scroll"),t=element("table"),th=element("thead"),tr=element("tr"),tb=element("tbody");
  for(const h of headers)tr.append(element("th",h));
  th.append(tr);t.append(th,tb);box.append(t);
  for(const cells of rows){
    const row=element("tr");
    for(const cell of cells){
      const c=element("td");c.append(cell instanceof Node?cell:element("span",cell??"—"));row.append(c);
    }
    tb.append(row);
  }
  return box;
}
function range(){
  const chosen=manifest?.scopes[scope.value];
  const lower=BigInt(chosen?.first_ns||0),upper=BigInt(chosen?.last_ns||0);
  const from=by("rangeStart").value?BigInt(Date.parse(by("rangeStart").value+"Z"))*1000000n:lower;
  const to=by("rangeEnd").value?BigInt(Date.parse(by("rangeEnd").value+"Z"))*1000000n:upper;
  const a=from>lower?from:lower,b=to<upper?to:upper;
  return a>b?[a,a]:[a,b];
}
function cursor(){
  const [a,b]=range();
  if(exact!==null&&exact>=a&&exact<=b)return String(exact);
  return String(a+(b-a)*BigInt(slider.value)/1000n);
}
function query(extra={}){
  return new URLSearchParams({dataset:dataset.value||"0",scope:scope.value,cursor:cursor(),after:String(range()[0]),...extra});
}
async function api(path,extra={}){
  const response=await fetch(path+"?"+query(extra)), result=await response.json();
  if(!response.ok)throw Error(result.error||"Không đọc được dữ liệu.");
  return result;
}
function chart(spec,all,markers=[]){
  const [title,group,fields,candle]=spec,box=section(title,group);
  let rows=all.filter(r=>r.group_id===group);
  if(candle)rows=[...new Map(rows.filter(r=>r.values.bar_open_seconds!=null&&r.values.close!=null)
    .map(r=>[r.values.bar_open_seconds,r])).values()];
  if(!rows.some(r=>fields.some(k=>decimal(r.values[k])!=null))){box.append(none());return box;}
  const canvas=element("canvas",null,"chart"),legend=element("div",null,"legend");
  canvas.setAttribute("role","img");canvas.setAttribute("aria-label",title);
  fields.forEach((f,i)=>{const k=element("span",labels[f]||f);k.style.color=colors[i];legend.append(k);});
  box.append(canvas,legend);
  requestAnimationFrame(()=>draw(canvas,rows,fields,candle,markers));
  return box;
}
function draw(canvas,rows,fields,candle,markers){
  const width=Math.max(canvas.clientWidth,200),height=canvas.clientHeight||270,dpr=window.devicePixelRatio||1;
  canvas.width=width*dpr;canvas.height=height*dpr;
  const ctx=canvas.getContext("2d");ctx.scale(dpr,dpr);
  const time=rows.map(r=>BigInt(r.anchor_ns)),first=range()[0],last=BigInt(cursor());
  const span=Number(last-first)||1;
  const left=58,right=width-14,top=17,bottom=height-28;
  const get=(row,k)=>decimal(row.values[k]);
  const list=rows.flatMap(r=>(candle?["high","low"]:fields).map(k=>get(r,k))).filter(v=>v!=null);
  let lo=Math.min(...list),hi=Math.max(...list);
  const margin=(hi-lo)*.08||Math.abs(hi)*.001||.001;lo-=margin;hi+=margin;
  const y=v=>bottom-(v-lo)/(hi-lo)*(bottom-top),x=i=>left+Number(time[i]-first)/span*(right-left);
  ctx.font="10px system-ui";ctx.textBaseline="middle";
  for(let k=0;k<=4;k++){
    const value=lo+(hi-lo)*k/4,h=y(value);
    ctx.strokeStyle="#2a3545";ctx.beginPath();ctx.moveTo(left,h);ctx.lineTo(right,h);ctx.stroke();
    ctx.fillStyle="#94a4b8";ctx.fillText(fmt(value),4,h);
    const axisTime=first+(last-first)*BigInt(k)/4n;
    const label=new Date(Number(axisTime/1000000n)).toISOString().slice(11,16);
    ctx.fillText(label,Math.min(left+(right-left)*k/4,right-26),height-10);
  }
  if(candle){
    const bar=Math.min(9,Math.max(1,(right-left)/rows.length*.72));
    rows.forEach((r,i)=>{
      const [o,h,l,c]=["open","high","low","close"].map(k=>get(r,k));
      if([o,h,l,c].includes(null))return;
      const a=x(i);ctx.strokeStyle=ctx.fillStyle=c>=o?colors[1]:colors[3];
      ctx.beginPath();ctx.moveTo(a,y(h));ctx.lineTo(a,y(l));ctx.stroke();
      ctx.fillRect(a-bar/2,Math.min(y(o),y(c)),bar,Math.max(1,Math.abs(y(o)-y(c))));
    });
    for(const mark of markers.filter(r=>r.phase==="CANDIDATE_INITIATION")){
      const instant=BigInt(mark.observed_ns);
      if(instant<first||instant>last)continue;
      const bx=left+Number(instant-first)/span*(right-left);
      ctx.fillStyle=colors[0];ctx.fillRect(bx,top,1,8);
    }
  }else{
    fields.forEach((f,j)=>{
      let connected=false;ctx.beginPath();ctx.strokeStyle=colors[j];ctx.lineWidth=1.5;
      rows.forEach((r,i)=>{
        const v=get(r,f);if(v===null){connected=false;return;}
        if(connected)ctx.lineTo(x(i),y(v));else ctx.moveTo(x(i),y(v));connected=true;
      });
      ctx.stroke();
    });
  }
}
function stateBox(state){
  const box=section("Trạng thái thị trường","Đến con trỏ đang chọn");
  if(!state){box.append(none());return box;}
  const grid=element("div",null,"state-grid");
  for(const [key,label] of Object.entries(stateLabels)){
    const row=element("div");row.append(element("span",label),element("strong",state.dimensions[key]||"—"));grid.append(row);
  }
  box.append(grid);return box;
}
function metrics(data){
  const list=element("div",null,"metrics");
  for(const [label,key] of [["Giá quan sát","close"],["Volume nến","volume"],["CVD của phiên","cvd"],["Spread BBO","spread_bps"]]){
    const row=data.findLast(r=>decimal(r.values[key])!=null),v=row?.values[key],card=element("article",null,"kpi");
    card.append(element("span",label),element("strong",fmt(v),key==="cvd"&&decimal(v)!=null?(Number(v)<0?"negative":"positive"):null));
    list.append(card);
  }
  return list;
}
function selectFilter(label,key,options){
  const input=element("select");input.setAttribute("aria-label",label);
  input.append(new Option(label,""),...options.map(([v,t])=>new Option(t,v)));
  input.value=filters[key]||"";input.onchange=()=>{filters[key]=input.value;refresh();};return input;
}
async function detail(id,target,outcomes=false){
  try{
    const data=await api("/api/cases/"+id,{outcome:outcomes?"1":"0"}),c=data.case;
    const box=section(c.primary_family+" · "+c.premise,c.phase);box.classList.add("case-detail");
    box.append(element("p",utc(c.anchor_ns)+" · "+c.scope+" · "+c.scale));
    for(const [name,items] of [["Hỗ trợ",c.supporting],["Phản chứng và giới hạn",c.contradicting],["Giả thuyết cạnh tranh",c.hypotheses],
      ["Điều chưa biết",c.unknowns],["Vô hiệu hóa",[c.invalidation]],["VSA và điểm khó",[c.vsa_notes,c.tricky]]]){
      const list=element("ul");for(const item of items)list.append(element("li",item));box.append(element("h3",name),list);
    }
    for(const [label,rows] of [["PAST",data.past],["NOW",data.now]]){
      const d=element("details");d.append(element("summary",label),
        table(["Mốc","Biến","Giá trị"],rows.flatMap(r=>Object.entries(r.values).filter(([,v])=>v!=null).map(([k,v])=>[utc(r.observed_ns),labels[k]||k,fmt(v)]))));box.append(d);
    }
    const proof=element("details");
    proof.append(element("summary","Tham chiếu lineage"),element("p",[...c.raw_refs,...c.normalized_refs].join(" · "),"code"));box.append(proof);
    const comparisons=element("details");
    comparisons.append(element("summary","Tương tự / đối lập · "+data.similarity.reference_count+" mốc trước neo"));
    for(const [label,rows] of [["Gần",data.similarity.similar],["Đối lập",data.similarity.contrasting]])
      for(const r of rows){
        const b=element("button",label+" · "+r.family+" · "+fmt(r.distance));b.onclick=()=>detail(r.case_id,target);comparisons.append(b);
      }
    box.append(comparisons);
    if(data.outcome)box.append(element("h3","Hậu nghiệm · "+data.outcome.status),
      table(["Đo lường","Giá trị"],Object.entries(data.outcome.values).map(([k,v])=>[k,fmt(v)])));
    else if(outcomes&&!data.outcome_path?.length)box.append(none("Hậu nghiệm chưa quan sát được tại con trỏ này."));
    if(data.outcome_path?.length){
      const after=element("details");after.append(element("summary","Đường giá sau neo"),
        table(["Mốc UTC","Giá quan sát"],data.outcome_path.map(r=>[utc(r.observed_ns),fmt(r.price)])));
      box.append(after);
    }
    const nav=element("div",null,"case-actions"),toggle=element("button",outcomes?"Ẩn hậu nghiệm":"Xem hậu nghiệm");
    toggle.onclick=()=>detail(id,target,!outcomes);nav.append(toggle);
    for(const ext of ["json","md"]){
      const link=element("a",ext.toUpperCase());link.href="/api/cases/"+id+"?"+query({format:ext,outcome:outcomes?"1":"0"});nav.append(link);
    }
    box.append(nav);target.replaceChildren(box);
  }catch(e){target.replaceChildren(none(e.message));}
}
async function refresh(){
  if(!manifest||!scope.value)return;
  const nonce=++sequence,selected=manifest.scopes[scope.value],page=workspaces.find(r=>r[0]===view);
  by("cursorTime").textContent=utc(cursor());by("exactCursor").value=cursor();by("pageTitle").textContent=page[1];
  by("notice").textContent=selected.clock==="archive_event_utc_simulated"?
    "Đồng hồ sự kiện mô phỏng · Không có L2 lịch sử":"Đồng hồ nhận collector · Dữ liệu thu theo phiên";
  const body=element("div",null,"stack");
  try{
    if(view==="health"){
      const p=section("Danh mục phạm vi",manifest.mode==="synthetic"?"Fixture tổng hợp":"Dữ liệu đã lưu");
      p.append(table(["Phạm vi","Đồng hồ","Bắt đầu","Kết thúc","Số đo"],Object.entries(manifest.scopes)
        .map(([k,s])=>[k,s.clock,utc(s.first_ns),utc(s.last_ns),s.measurements])));
      const q=section("Giới hạn dữ liệu và phát hành");
      q.append(table(["Hạng mục","Trạng thái"],[["Tardis historical L2","BLOCKED_PENDING_HOST_APPROVAL"],
        ["Tuổi quote native","PARTIAL"],["Thanh lý","SUBSCRIBED_NO_EVENT_OBSERVED"],
        ["Tham chiếu sự kiện","NOT_RUN"],["G7 / G8","NOT_RUN"],["Quy tắc quan sát","NOT_VALIDATED"]]));
      const limitations=manifest.dataset?.limitations||{};
      if(Object.keys(limitations).length)q.append(table(["Nguồn","Trạng thái của dataset"],Object.entries(limitations)));
      body.append(p,q);
    }else if(view==="overview"){
      const overlay=by("overlay").value;
      const [rows,state,episodes]=await Promise.all([api("/api/series",{groups:[...new Set([...page[3],...(overlay?[overlay]:[])])].join(","),scale:scale.value}),
        api("/api/state"),api("/api/episodes")]);
      const columns=element("div",null,"columns");columns.append(chart(plots.price[0],rows,episodes),stateBox(state));
      body.append(metrics(rows),columns,chart(plots.price[1],rows));
      const overlaySpec={M02:plots.flow[1],M03:plots.book[0],M04:plots.book[2],M08:plots.wave[0]}[overlay];
      if(overlaySpec)body.append(chart(overlaySpec,rows));
    }else if(view==="families"){
      const [data,diagnostics]=await Promise.all([api("/api/families"),api("/api/diagnostics",
        {by_scale:diagnosticsByScale?"1":"0",outcome:showFollowup?"1":"0"})]);
      const card=section("Mười tám họ quan sát","Thử nghiệm · chưa kiểm định");
      card.append(table(["Họ","Tên gốc","Kết quả theo phạm vi","Điều kiện đề xuất"],
        Object.entries(registry.families).map(([id,f])=>[id,registry.family_contracts[id].name,
          data.filter(r=>r.family_id===id).map(r=>r.status+" ("+r.n+")").join(" · ")||"BLOCKED_BY_DATA",f.premise])));
      const diag=section("Chẩn đoán mật độ ứng viên","Mốc và episode có thể chồng lấn");
      const tools=element("div",null,"filters");
      const grouped=element("button",diagnosticsByScale?"Gộp các khung":"Tách theo khung");
      grouped.onclick=()=>{diagnosticsByScale=!diagnosticsByScale;refresh();};
      const outcome=element("button",showFollowup?"Ẩn thống kê hậu nghiệm":"Xem thống kê hậu nghiệm");
      outcome.onclick=()=>{showFollowup=!showFollowup;refresh();};tools.append(grouped,outcome);
      diag.append(tools,table(["Họ","Khung","Đủ điều kiện","Tỷ lệ kích hoạt","Episode","Chồng lấn","Có parent","Liên kết episode trước","Chất lượng","Censor quan sát","Giây quan sát"],
        diagnostics.rows.map(r=>[r.family_id,r.scale,r.eligible_anchors,r.activation_rate==null?"—":fmt(r.activation_rate*100)+"%",
          r.candidate_episodes,r.overlap_episodes,r.parent_linked,r.prior_episode_linked,
          Object.entries(r.case_quality_counts||{}).map(([k,v])=>k+" "+v).join(" · "),r.quality_censored,fmt(r.mean_observed_duration_seconds)])));
      if(showFollowup)diag.append(table(["Họ","Khung","Có hậu nghiệm","Censor khi kết thúc run"],
        (diagnostics.retrospective||[]).map(r=>[r.family_id,r.scale,r.available_followup,r.run_censored])));
      body.append(card,diag);
    }else if(view==="library"){
      const rows=await api("/api/cases",Object.fromEntries(Object.entries(filters).filter(([,v])=>v)));
      const card=section("Thư viện tình huống","Hồ sơ theo con trỏ"),options=element("div",null,"filters"),target=element("div");
      options.append(selectFilter("Tất cả họ","family",Object.keys(registry.families).map(k=>[k,k])),
        selectFilter("Vòng đời","phase",["CANDIDATE_INITIATION","PROPAGATION","PULLBACK","COMPRESSION","MATURITY","CENSORING","COMPLETION"].map(k=>[k,k])),
        selectFilter("VSA","vsa",[["high","Volume ≥ nền"],["low","Volume < nền"]]),
        selectFilter("Giá","market_state",[["Tăng","Tăng"],["Giảm","Giảm"]]),
        selectFilter("Flow","flow",[["Nghiêng mua","Nghiêng mua"],["Nghiêng bán","Nghiêng bán"]]),
        selectFilter("Thanh khoản","liquidity",[["Suy giảm","Suy giảm"],["Có L2","Có L2"]]),
        selectFilter("Chất lượng","quality",[["PROVISIONAL_OBSERVATION","Ứng viên thử nghiệm"]]));
      const date=element("input");date.type="date";date.ariaLabel="Từ ngày UTC";
      if(filters.after)date.value=new Date(Number(BigInt(filters.after)/1000000n)).toISOString().slice(0,10);
      date.onchange=()=>{filters.after=date.value?String(BigInt(Date.parse(date.value))*1000000n):"";refresh();};options.append(date);
      card.append(options,rows.length?table(["Neo UTC","Họ","Luận điểm","Vòng đời","Khung",""],rows.map(c=>{
        const b=element("button","Mở");b.onclick=()=>detail(c.case_id,target);
        return [utc(c.anchor_ns),c.primary_family,c.premise,c.current_phase,c.scale,b];
      })):none("Chưa có ứng viên ở phạm vi và bộ lọc này."));
      body.append(card,target);
    }else{
      const [rows,episode]=await Promise.all([api("/api/series",{groups:page[3].join(","),scale:scale.value}),
        view==="wave"?api("/api/episodes"):Promise.resolve([])]);
      for(const spec of plots[view]||[])body.append(chart(spec,rows));
      if(view==="wave"){
        const card=section("Ứng viên và chuyển trạng thái");
        card.append(episode.length?table(["Neo","Họ","Khung","Trạng thái","Ghi nhận"],episode.map(e=>
          [utc(e.observed_ns),e.family_id,e.scale,e.phase,e.reason])):none("Chưa có mốc vòng đời."));body.append(card);
      }
      if(rows.length){
        const card=section("Quan sát mới nhất tại con trỏ");
        card.append(table(["Neo","Mã","Chất lượng","Đo lường"],rows.slice(-6).reverse().map(r=>[utc(r.anchor_ns),r.group_id,r.quality,
          Object.entries(r.values).filter(([,v])=>v!=null).map(([k,v])=>k+": "+fmt(v)).join(" · ")])));body.append(card);
      }
    }
    if(nonce===sequence)host.replaceChildren(body);
  }catch(e){if(nonce===sequence)host.replaceChildren(none(e.message));}
}
function populateScopes(){
  const all=Object.entries(manifest.scopes).filter(([,x])=>x.first_ns);
  const previous=scope.value;
  scope.replaceChildren();
  for(const [id,x] of all){
    if((!venue.value||x.venue===venue.value)&&(!instrument.value||x.key.includes(":"+instrument.value+":")))
      scope.append(new Option(id,id));
  }
  if([...scope.options].some(v=>v.value===previous))scope.value=previous;
  if(!scope.value)host.replaceChildren(none("Không có phạm vi theo bộ lọc công cụ."));
}
async function loadDataset(){
  manifest=await api("/api/manifest");
  by("dataMode").textContent=manifest.mode==="synthetic"?"FIXTURE TỔNG HỢP":"DỮ LIỆU ĐÃ LƯU";
  const rows=Object.values(manifest.scopes);
  venue.replaceChildren(new Option("Tất cả venue",""),...[...new Set(rows.map(r=>r.venue))].sort().map(v=>new Option(v,v)));
  instrument.replaceChildren(new Option("Tất cả instrument",""),...[...new Set(rows.map(r=>r.key.split(":")[2]))].sort().map(v=>new Option(v,v)));
  populateScopes();
  const preferred=[...scope.options].find(x=>x.value.startsWith("archive-binance-perpetual"));
  if(preferred)scope.value=preferred.value;
  reset();refresh();
}
function reset(){
  exact=null;slider.value=1000;by("rangeStart").value="";by("rangeEnd").value="";
}
async function init(){
  try{
    const [available,contract]=await Promise.all([api("/api/datasets"),api("/api/registry")]);
    registry=contract;
    for(const item of available)dataset.append(new Option(item.label+" · "+item.mode,item.id));
    const nav=by("nav");
    for(const [id,label,ico] of workspaces){
      const b=element("button");b.append(element("span",ico,"nav-icon"),element("span",label));
      if(id===view)b.setAttribute("aria-current","page");
      b.onclick=()=>{view=id;for(const n of nav.children)n.removeAttribute("aria-current");b.setAttribute("aria-current","page");refresh();};
      nav.append(b);
    }
    dataset.onchange=()=>loadDataset().catch(e=>{by("notice").textContent=e.message;});
    venue.onchange=instrument.onchange=()=>{populateScopes();reset();refresh();};
    scope.onchange=()=>{reset();refresh();};
    scale.onchange=by("overlay").onchange=()=>refresh();
    by("rangeStart").onchange=by("rangeEnd").onchange=()=>{exact=null;refresh();};
    by("exactCursor").onchange=()=>{
      try{
        if(!/^[0-9]+$/.test(by("exactCursor").value))throw Error("Nhập UTC nanosecond nguyên.");
        const value=BigInt(by("exactCursor").value),[a,b]=range();
        if(value<a||value>b)throw Error("Neo nằm ngoài cửa sổ.");
        exact=value;slider.value=a===b?1000:Number((value-a)*1000n/(b-a));refresh();
      }catch(e){by("notice").textContent=e.message;}
    };
    slider.oninput=()=>{exact=null;by("cursorTime").textContent=utc(cursor());by("exactCursor").value=cursor();};
    slider.onchange=()=>refresh();
    const play=by("play");
    play.onclick=()=>{
      if(timer){clearInterval(timer);timer=null;play.textContent="▶ Phát lại";return;}
      exact=null;
      if(Number(slider.value)===1000)slider.value=0;
      play.textContent="❚❚ Tạm dừng";refresh();
      timer=setInterval(()=>{
        slider.value=Math.min(1000,Number(slider.value)+20*Number(by("speed").value));refresh();
        if(Number(slider.value)===1000){clearInterval(timer);timer=null;play.textContent="▶ Phát lại";}
      },550);
    };
    let debounce;window.addEventListener("resize",()=>{clearTimeout(debounce);debounce=setTimeout(refresh,150);});
    await loadDataset();
  }catch(e){by("notice").textContent="Không đọc được terminal: "+e.message;}
}
init();
