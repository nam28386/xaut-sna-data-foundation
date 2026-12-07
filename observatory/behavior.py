"""Provisional multi-label observations, episode transitions and separated outcomes."""

from collections import defaultdict, deque
from hashlib import sha256

from .contracts import MINUTE, SCALES, SECOND, config
from .measure import D, ZERO, ratio, sign, values_arrow


def rules(v, h):
    def n(k):
        return v.get(k) if v.get(k) is not None else ZERO
    def known(*ks):
        return all(v.get(k) is not None for k in ks)
    imbalance = abs(n("flow_imbalance"))
    return {
        "F01": (known("return","cross_spread_bps"),abs(n("return"))>=h["displacement"] and n("cross_spread_bps")!=0),
        "F02": (known("depth_deficit"),n("depth_deficit")>=h["depth_deficit"]),
        "F03": (known("flow_imbalance","flow_persistence"),imbalance>=h["imbalance"] and n("flow_persistence")>=h["persistence"]),
        "F04": (known("impact_efficiency","replenishment","flow_imbalance"),imbalance>=h["imbalance"]
                and n("impact_efficiency")<=h["weak_impact"] and n("replenishment")>0),
        "F05": (known("relative_range","acceleration"),n("relative_range")>=h["expansion"]
                and abs(n("acceleration"))>=h["displacement"]),
        "F06": (known("near_volume_share","rejection_observed"),n("near_volume_share")>=h["value_share"]
                or bool(n("rejection_observed"))),
        "F07": (known("flow_reversal","depth_migration"),bool(n("flow_reversal")) and n("depth_migration")!=0),
        "F08": (False,False),
        "F09": (False,False),
        "F10": (known("flow_reversal") or known("flow_pause"),bool(n("flow_reversal") or n("flow_pause"))),
        "F11": (known("cross_spread_bps"),abs(n("cross_spread_bps"))>=h["cross_bps"]),
        "F12": (known("reinitiation"),bool(n("reinitiation"))),
        "F13": (known("compression","release"),bool(n("compression") or n("release"))),
        "F14": (known("pullback_depth","pullback_seconds"),n("pullback_depth")>=h["pullback"] and n("pullback_seconds")>0),
        "F15": (known("turn_candidate"),bool(n("turn_candidate"))),
        "F16": (known("value_migration_bps"),abs(n("value_migration_bps"))>=h["auction_bps"]),
        "F17": (known("scale_disagreement"),bool(n("scale_disagreement"))),
        "F18": (known("maturity","deceleration"),n("maturity")>=h["maturity"] and n("deceleration")>0),
    }


def dimensions_phase(state, age):
    v=state["values"]
    if v.get("reinitiation"):
        return "RE_INITIATION"
    if v.get("pullback_seconds"):
        return "PULLBACK"
    if v.get("compression"):
        return "COMPRESSION"
    if v.get("flow_reversal") or v.get("flow_pause"):
        return "EXHAUSTION_LIKE"
    if age >= 5 and v.get("deceleration"):
        return "MATURITY"
    return "PROPAGATION"


def evaluate(state):
    registry=config()
    out={}
    v=state["values"]
    thresholds={k:D(x) for k,x in registry["parameters"]["thresholds"].items()}
    predicates=rules(v,thresholds)
    for fid,spec in registry["families"].items():
        if state["scale"] not in spec["scales"]:
            continue
        original=registry["family_contracts"][fid]
        missing=sorted(set(original["required_capabilities"])-state["capabilities"])
        missing_groups=[g for g in spec["required"] if state["groups"].get(g) != "VERIFIED_INPUT"]
        known,active=predicates[fid]
        if missing:
            status="BLOCKED_BY_DATA"
        elif fid in {"F08","F09"}:
            status,missing="PARTIAL_EVIDENCE",["Định danh giả thuyết hedge và dữ liệu hợp lệ cùng strike"]
        elif state["dimensions"]["quality"]=="INSUFFICIENT_HISTORY" and (
                "M01" in spec["required"] or "M08" in spec["required"]):
            status="INSUFFICIENT_HISTORY"
        elif missing_groups or not known:
            status="PARTIAL_EVIDENCE"
        elif active:
            status="CANDIDATE_DETECTED"
        else:
            status="NO_CANDIDATE_DETECTED"
        out[fid]=(status,missing+missing_groups)
    return out


def counterevidence(family, values):
    """Report observable qualifications without turning absence into a contradiction."""
    evidence=[]
    direction=sign(values.get("signed_volume"))
    step=sign(values.get("mid_displacement")) or sign(values.get("return"))
    if family in {"F01","F03","F04","F05","F07","F10","F11","F18"} and direction*step<0:
        evidence.append("Dấu dòng khớp ngược hướng dịch chuyển giá tại neo.")
    if family in {"F02","F04","F07"} and values.get("depth_deficit") is not None and values["depth_deficit"]==0:
        evidence.append("Depth quan sát tại bước gần nhất chưa ghi nhận thiếu hụt.")
    if family in {"F01","F11"} and values.get("relative_return") is not None and values["relative_return"]==0:
        evidence.append("Hai venue không cho thấy chênh lệch return trên cặp quan sát gần nhất.")
    if family in {"F06","F16"} and values.get("near_volume_share") is not None and values["near_volume_share"]<D(".5"):
        evidence.append("Dưới một nửa lượng tape trong vùng quanh mốc tham chiếu.")
    if family in {"F12","F14","F15","F17","F18"} and values.get("scale_disagreement"):
        evidence.append("Các khung đủ quan sát đang cho hướng khác nhau.")
    return evidence or ["Chưa thấy phản chứng trong các biến đối chiếu tại neo; kiểm định ngoài mẫu chưa chạy."]



def key_of(*values):
    return sha256("|".join(map(str,values)).encode()).hexdigest()[:24]


class Episodes:
    def __init__(self, dataset, revision):
        self.dataset=dataset
        self.revision=revision
        self.active={}
        self.recent={}
        self.past={}
        self.evaluations=[]
        self.cases=[]
        self.case_past=[]
        self.case_now=[]
        self.transitions=[]
        self.outcomes=[]
        self.outcome_path=[]

    def step(self,state):
        fid_status=evaluate(state)
        clock=state["anchor_ns"]
        identity=(state["scope"],state["scale"])
        p=config()["parameters"]
        stamps={k:state[k] for k in ("scope","instrument_key","venue","session","event_ts_ns","publish_ts_ns",
                                    "receive_ts_ns","input_ready_ts_ns","processing_ts_ns","available_ts_ns",
                                    "replay_clock","anchor_ns","scale")}
        accepted=[fid for fid,(status,_) in fid_status.items() if status=="CANDIDATE_DETECTED"]
        for fid,(status,missing) in fid_status.items():
            self.evaluations.append(dict(stamps,family_id=fid,status=status,missing=missing,
                                    reason=config()["families"][fid]["candidate"],
                                    eligible=status in {"NO_CANDIDATE_DETECTED","CANDIDATE_DETECTED"},
                                    validation_status="EMPIRICALLY_UNVALIDATED"))
            identity_key=(*identity,fid)
            previous=self.active.get(identity_key)
            if previous:
                case=previous["case"]
                gap=clock-previous["last"]["anchor_ns"]
                gap_limit=(p["live_step_seconds"]*SECOND if state["replay_clock"]=="collector_receive_utc"
                           and state["scale"]=="M1" else SCALES[state["scale"]]*MINUTE)*p["max_episode_gap_steps"]
                # A bar-close fixture can use declared step larger than a live one-second anchor.
                if state["scope"].startswith("fixture-"):
                    gap_limit=SCALES[state["scale"]]*MINUTE*p["max_episode_gap_steps"]
                epoch_break=(previous["last"]["epoch"] != state["epoch"]
                             and ("M03" in config()["families"][fid]["required"]
                                  or "M04" in config()["families"][fid]["required"]))
                if gap>gap_limit or epoch_break or status not in {"CANDIDATE_DETECTED","NO_CANDIDATE_DETECTED"}:
                    self.finish(identity_key,state,"CENSORING","Gián đoạn, đổi epoch hoặc mất đầu vào.",clock)
                    continue
                previous["path"].append(state)
                previous["last"]=state
                previous["misses"]=0 if fid in accepted else previous["misses"]+1
                if previous["misses"]>=p["release_after_observations"]:
                    self.finish(identity_key,state,"INVALIDATION","Premise mất ở hai quan sát liên tiếp.",clock)
                elif len(previous["path"])>=p["max_episode_observations"]:
                    self.finish(identity_key,state,"COMPLETION","Đạt giới hạn cửa sổ quan sát.",clock)
                else:
                    phase=dimensions_phase(state,len(previous["path"]))
                    if phase!=previous["phase"]:
                        previous["phase"]=phase
                        self.transition(state,case,phase,"Đã quan sát chuyển trạng thái.")
            elif fid in accepted:
                self.begin(identity,state,stamps,fid,accepted)
        self.past[identity]=state

    def begin(self,identity,state,stamps,fid,accepted):
        clock=state["anchor_ns"]
        spec=config()["families"][fid]
        k=(*identity,fid)
        previous=self.recent.get(k)
        parent_candidates=[
            episode["case"] for (scope,scale,_),episode in self.active.items()
            if scope==identity[0] and SCALES[scale]>SCALES[identity[1]]]
        parent=min(parent_candidates,key=lambda c:(SCALES[c["scale"]],-c["anchor_ns"],c["case_id"]),default=None)
        case_id=key_of(self.dataset,*identity,fid,clock)
        refs={key:state[key] for key in ("raw_refs","normalized_refs")}
        values=state["values"]
        important=[(name,values[name]) for name in (
            "return","relative_volume","relative_range","flow_imbalance","ofi","spread_bps","depth_deficit",
            "impact_efficiency","pullback_depth","value_migration_bps","cross_spread_bps")
            if values.get(name) is not None]
        favorable=[f"{name} = {number:f}" for name,number in important]
        hypotheses=[text.strip() for text in spec["hypotheses"].split(";")]
        unavailable = ["Cơ chế và danh tính tác nhân chưa xác minh."]
        if fid in {"F01","F11"}:
            unavailable.append("Thiếu tham chiếu sự kiện ngoài và thứ tự nhân quả của hai sàn.")
        case=dict(stamps,**refs,case_id=case_id,dataset=self.dataset,code_version=self.revision,start_ns=clock,
                  primary_family=fid,secondary_families=[f for f in accepted if f!=fid],
                  parent_case_id=parent["case_id"] if parent else None,previous_case_id=previous,
                  outcome_id=key_of("outcome",case_id),phase="CANDIDATE_INITIATION",
                  premise=spec["premise"],supporting=favorable or [spec["candidate"]],
                  contradicting=counterevidence(fid,values),
                  hypotheses=hypotheses,invalidation=spec["invalidation"],
                  vsa_notes=(f"RV={values['relative_volume']:f}, RR={values['relative_range']:f}"
                             if values.get("relative_volume") is not None and values.get("relative_range") is not None
                             else "Chưa đủ nến đóng cùng khung."),
                  tricky="Nhãn có thể đồng thời với họ khác và bị kiểm duyệt khi mất nguồn.",
                  unknowns=unavailable,quality="PROVISIONAL_OBSERVATION",dimensions=state["dimensions"])
        self.cases.append(case)
        self.case_now.append(dict(case_id=case_id,observed_ns=clock,values=values,status="CANDIDATE_DETECTED",**refs))
        past=self.past.get(identity)
        if past and past["anchor_ns"]<clock:
            self.case_past.append({**{k:past[k] for k in ("values","dimensions","epoch","raw_refs","normalized_refs")},
                                   "case_id":case_id,"observed_ns":past["anchor_ns"]})
        self.active[k]={"case":case,"path":[state],"last":state,"misses":0,"phase":"CANDIDATE_INITIATION"}
        self.recent[k]=case_id
        self.transition(state,case,"CANDIDATE_INITIATION","Premise đạt trong dữ liệu đến neo.")

    def transition(self,state,case,phase,reason,*,end=None):
        self.transitions.append({**{k:state[k] for k in ("scope","instrument_key","venue","session","scale")},
                                 "case_id":case["case_id"],"observed_ns":state["anchor_ns"],"end_ns":end,
                                 "family_id":case["primary_family"],"phase":phase,"reason":reason})

    def finish(self,identity,state,phase,reason,when,*,retrospective=False):
        episode=self.active.pop(identity)
        case=episode["case"]
        path=episode["path"]
        if not retrospective:
            self.transition(state,case,phase,reason,end=when if phase!="CENSORING" else None)
        field="mid" if path[0]["values"].get("mid") is not None else "close"
        values=[x["values"][field] for x in path if x["values"].get(field) is not None]
        self.outcome_path.extend({
            "outcome_id":case["outcome_id"],"case_id":case["case_id"],"observed_ns":item["anchor_ns"],
            "price":item["values"][field],"price_field":field,"epoch":item["epoch"],
            "raw_refs":item["raw_refs"],"normalized_refs":item["normalized_refs"],
        } for item in path[1:] if item["values"].get(field) is not None)
        move=values[-1]-values[0] if len(values)>1 else None
        peak=max((abs(v-values[0]) for v in values),default=ZERO)
        start=path[0]["values"]
        direction = sign(start.get("signed_volume")) or sign(start.get("return"))
        adverse=max((-(v-values[0])*direction for v in values),default=ZERO) if direction else None
        retention=ratio(abs(move),peak) if move is not None else None
        self.outcomes.append(dict(outcome_id=case["outcome_id"],case_id=case["case_id"],scope=case["scope"],
            observed_ns=when,end_ns=when if phase!="CENSORING" else None,
            status="RUN_CENSORED" if retrospective else phase,
            values=values_arrow({"markout":move,"signed_markout":move*direction if move is not None and direction else None,
                                 "peak_displacement":peak if len(values)>1 else None,"adverse_excursion":adverse,
                                 "retention":retention,"decay":1-retention if retention is not None else None}),
            raw_refs=sorted({ref for x in path for ref in x["raw_refs"]}),
            normalized_refs=sorted({ref for x in path for ref in x["normalized_refs"]})))

    def close(self, endpoints=None):
        # File/run truncation is a retrospective data property, never an observed
        # transition. A longer prefix can extend the active episode unchanged.
        for key,ep in list(self.active.items()):
            state=ep["last"]
            endpoint=(endpoints or {}).get(state["scope"]) or state["anchor_ns"]
            self.finish(key,state,"CENSORING","Hết phạm vi replay đã chọn.",endpoint,retrospective=True)
