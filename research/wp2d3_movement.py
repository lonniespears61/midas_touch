"""Print WP2D.3 aggregate tables. Argument: local WP2A SPY_all.csv."""
import csv
import hashlib
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from midas_core.movement import Outlook, historical_scales, movement_step
from midas_core.pythagoras import Snapshot, completed_bar, endpoint_return
from research.wp2b_baseline import DIGEST, summarize


def sign(value):
    return int(value > 0) - int(value < 0)


def load_days(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Expected original WP2A export")
    sessions = defaultdict(dict)
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            if row["session"] != "regular":
                continue
            start = datetime.fromisoformat(row["bar_start_et"])
            minute = start.hour*60 + start.minute - 570
            sessions[start.date()][minute] = dict(timestamp=start.isoformat(), **{
                key:float(row[key]) for key in ("open","high","low","close","volume")})
    days = []
    for date, minutes in sorted(sessions.items()):
        grid = []
        value_sum = volume_sum = 0
        for slot in range(78):
            rows = [minutes[i] for i in range(slot*5,slot*5+5) if i in minutes]
            if len(rows) != 5:
                grid.append(None)
                continue
            end = datetime.fromisoformat(rows[-1]["timestamp"]) + timedelta(minutes=1)
            snapshot = Snapshot(f"{DIGEST}/SPY/{date}/{slot}",end,end,end)
            bar = completed_bar(rows,5,snapshot).value
            move = float(endpoint_return(bar["open"],bar["close"],"basis_points",snapshot).value)
            for r in rows:
                value_sum += (r["high"]+r["low"]+r["close"])/3*r["volume"]
                volume_sum += r["volume"]
            grid.append((snapshot,bar,move,sign(bar["close"]-value_sum/volume_sum)))
        days.append(grid)
    if len(days)!=90:
        raise ValueError("Unexpected session count")
    return days


def future_label(states, index):
    """Restricted duration and first confirmed reversal, given three complete future slots."""
    future = states[index+1:index+4]
    if len(future)!=3 or not all(future):
        return None
    start = states[index].end
    if any(state.end-start != timedelta(minutes=5*step) for step,state in enumerate(future,1)):
        return None
    for state in future:
        if state.phase=="reversal":
            return 1,(state.end-start).total_seconds()/60
    return 0,15


def collect(days):
    metrics = [defaultdict(list) for _ in days]
    training = defaultdict(list)
    models = {}
    returns = [[block[2] if block else None for block in day] for day in days]
    for d in range(20,len(days)):
        if d==63:
            models = {group:Outlook.fit(labels) for group,labels in training.items()}
        day, values = days[d], metrics[d]
        bins, pooled = historical_scales(returns[d-20:d])
        states = []
        previous = None
        for i, block in enumerate(day):
            scale = bins[i//6]
            if block and scale:
                snap,bar,move,vwap = block
                previous = movement_step(previous,bar["open"],bar["close"],scale,snap).value
                values[f"slot {i//6:02d} normal bp"].append(scale)
                values[f"slot {i//6:02d} observed abs bp"].append(abs(move))
                if pooled:
                    values["clock minus pooled MAE bp"].append(abs(abs(move)-scale)-abs(abs(move)-pooled))
            else:
                previous = None
            states.append(previous)
        for i,state in enumerate(states):
            if state is None:
                continue
            for phase in ("ordinary","trend","pullback","reversal"):
                values[f"{phase} %"].append(100*(state.phase==phase))
            if not state.direction:
                continue
            values["active elapsed min"].append(state.age_minutes)
            values["active signed bp"].append(state.displacement_bp)
            values["active absolute bp"].append(abs(state.displacement_bp))
            values["active strength multiples"].append(state.strength)
            if i+1>=len(day) or states[i+1] is None:
                continue
            direction = state.direction
            next_sign = sign(day[i+1][2])
            continuation = int(next_sign==direction)
            opposite = -sign(day[i][2])
            if opposite:
                benchmark = int(next_sign==opposite)
                for key,val in [("5m trend hit",continuation),("5m reversal hit",benchmark),
                                ("5m paired gain",continuation-benchmark),
                                ("5m disagree",opposite!=direction),("5m flat",next_sign==0)]:
                    values[key].append(100*val)
            label = future_label(states,i)
            if label is None:
                continue
            reverse, minutes = label
            vwap = day[i][3]
            if vwap:
                future_sign = sign(day[i+3][1]["close"]-day[i][1]["close"])
                hit, ref = int(future_sign==direction),int(future_sign==vwap)
                for key,val in [("15m trend hit",hit),("15m VWAP hit",ref),("15m paired gain",hit-ref),
                                ("15m disagree",direction!=vwap),("15m flat",future_sign==0)]:
                    values[key].append(100*val)
            group = "pullback" if state.phase=="pullback" else "other active"
            for category in (group,"pooled"):
                values[category+" continues %"].append(100*continuation)
                values[category+" exhausts %"].append(100*reverse)
                values[category+" remaining min"].append(minutes)
                values[category+" next flat %"].append(100*(next_sign==0))
                if d<63:
                    training[category].append((continuation,reverse,minutes))
            if d>=63:
                for name,model in [("conditional",models[group]),("constant",models["pooled"])]:
                    losses = {"continue Brier":(model.continuation_probability-continuation)**2,
                              "exhaust Brier":(model.exhaustion_probability-reverse)**2,
                              "duration MAE min":abs(model.capped_minutes-minutes)}
                    for key,loss in losses.items():
                        if "Brier" in key:
                            key += " x 10000"
                            loss *= 10000
                        values[name+" "+key].append(loss)
                        if name=="constant":
                            values["paired "+key].append(values["conditional "+key][-1]-loss)
    return metrics


def main(path):
    metrics = collect(load_days(path))
    parts = [metrics[20:63],metrics[63:]]
    print("| Measure | Development N | Estimate [95% interval] | Evaluation N | Estimate [95% interval] |")
    print("|---|---:|---:|---:|---:|")
    for key in sorted(set().union(*(m.keys() for m in metrics))):
        cells = [key]
        for part in parts:
            sums = [(sum(m[key]),len(m[key])) for m in part]
            n = sum(count for _,count in sums)
            cells.extend([str(n),summarize(sums) if n else "—"])
        print("| "+" | ".join(cells)+" |")


if __name__=="__main__":
    main(Path(sys.argv[1]))
