#!/usr/bin/env python3
"""核算两组同机对照的原始轮次，生成可离线查看的性能对比图表。"""

import argparse
import html
import json
import math
from pathlib import Path
import re
from statistics import median
import sys


KEYS = ("LUDP", "uftrace-ret")


def number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError("存在非数值或非有限的测量值")
    return value


def read_run(path, workload):
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("输入必须是对比驱动生成的 summary.json")
    if not re.search(r"\buftrace\s+v?\d+\.\d+", raw["version"]):
        raise ValueError("无法确认 uftrace 工具信息")
    if not isinstance(raw["kernel"], str) or not raw["kernel"].strip():
        raise ValueError("缺少内核版本")
    rows = raw["rounds"]
    if not isinstance(rows, list) or len(rows) != 5:
        raise ValueError("需要 5 轮正式数据，不含第 0 轮")
    if raw["workload"] != workload:
        raise ValueError("请依次提供 getpid 和 six 的测量结果")
    expected = "verified_return_count" if workload == "getpid" else "verified_six_and_return_count"
    for i, row in enumerate(rows, 1):
        for key in ("baseline", "uftrace", *KEYS):
            if number(row[key]) <= 0:
                raise ValueError(f"第 {i} 轮 {key} 的每次调用总耗时应为正")
        log = path.parent / f"{i}-uftrace-ret.log"
        if f"{expected}=1010000" not in log.read_text(encoding="utf-8").splitlines():
            raise ValueError(f"第 {i} 轮回放与 {workload} 的样本数不符")
    values, medians = [], []
    for key in KEYS:
        xs = [round(row[key] - row["baseline"], 6) for row in rows]
        claimed = raw["differences_ns"][key]
        if not isinstance(claimed, list) or xs != [number(x) for x in claimed]:
            raise ValueError(f"{key} 的逐轮增量与原始耗时不符")
        if median(xs) != number(raw["median_ns"][key]):
            raise ValueError(f"{key} 的五轮中位数不符")
        values.append(xs)
        medians.append(median(xs))
    return (raw["kernel"], raw["version"], raw["source_digest"], raw["cpus"], raw["group"], raw["driver_sha256"]), values, medians


STYLE = """
*{box-sizing:border-box}
html{font-size:min(1vw,1.78vh)}
body{margin:0;min-height:100vh;display:grid;place-items:center;
  font-family:"Noto Sans CJK SC","Microsoft YaHei","PingFang SC",sans-serif;
  font-variant-numeric:tabular-nums;color:#102f45;background:#f3f8fa;
  --teal:#007e73;--blue:#2c60b4;--muted:#456277;--line:#dbe7ed}
main{width:93rem}
header,.caption,.summary,.delta,.legend,.tools{display:flex;align-items:center;justify-content:space-between}
header{margin-bottom:1.35rem;align-items:flex-end}
.kicker{margin:0 0 .36rem;font-size:1.12rem;letter-spacing:.045em;color:var(--muted)}
h1,h2,p{margin:0}h1{font-size:2.54rem;line-height:1.25;letter-spacing:.015em}
.tools{gap:1.5rem;padding-bottom:.3rem;font-size:1.24rem;font-weight:600}
.tools span{display:flex;align-items:center;gap:.5rem}
.tools i{width:1.24rem;height:.72rem;border-radius:.16rem}
.t{color:var(--teal)}.b{color:var(--blue)}i.t{background:var(--teal)}i.b{background:var(--blue)}
.panels{display:grid;grid-template-columns:1fr 1fr;gap:1.65rem}
article{background:white;border:1px solid #dae6ed;border-radius:1.1rem;padding:1.35rem 1.65rem 1.15rem;
  box-shadow:0 .25rem .7rem #183e5106}
.caption{padding-bottom:.9rem;border-bottom:1px solid var(--line)}
h2{font:700 2.08rem/1.2 "DejaVu Sans Mono",monospace;letter-spacing:-.035em}
.caption span{font-size:1.23rem;color:var(--muted)}
.summary{padding:.94rem 0 .96rem;justify-content:flex-start;gap:2.2rem}
.summary>div{display:flex;align-items:baseline;gap:.52rem}
.summary small{color:var(--muted);font-size:1.12rem;line-height:1.4}
.summary b{font-size:2.14rem;line-height:1.2;font-weight:700}
.summary label{font-size:1.09rem;font-weight:600}
.delta{background:#f0f5f9;line-height:1.4;border-radius:.5rem;padding:.65rem .8rem;font-size:1.15rem}
.delta strong{font-size:1.23rem}.delta span{color:var(--muted)}
.legend{font-size:1rem;color:var(--muted);margin:.88rem 0 .28rem}
.pair{display:grid;grid-template-columns:3.9rem 1fr 5.3rem;align-items:center;
  gap:.14rem .64rem;padding:.34rem 0;border-top:1px solid #e7eef2}
.pair>span{grid-row:span 2;font-size:1.09rem;color:var(--muted)}
.pair strong{font:600 1.17rem/1.3 "DejaVu Sans Mono",monospace;text-align:right}
.track{height:.85rem;background:#eff4f7;position:relative;border-radius:.14rem}
.track i{position:absolute;top:0;bottom:0;border-radius:.14rem}
.track em{position:absolute;top:-.14rem;bottom:-.14rem;width:1px;background:#6b8695}
footer{display:flex;justify-content:space-between;align-items:center;
  color:var(--muted);font-size:1.06rem;margin-top:1.15rem;line-height:1.55}
footer b{font-weight:600;color:#173e53}
"""


def fmt(n):
    return f"{n:.3f}" if abs(n) < 1000 else f"{n:.1f}"


def panel(name, detail, measurement, lo, hi):
    _, series, mids = measurement
    gap = round(mids[0] - mids[1], 6)
    if gap == 0:
        description = "两者中位数相同"
    else:
        direction = "高" if gap > 0 else "低"
        amount = f"{abs(gap):.3f}" if abs(gap) >= .001 else f"{abs(gap):.6f}"
        description = f"LUDP 中位数{direction} {amount} ns/次"
    lower = sum(a < b for a, b in zip(*series))
    origin = -lo * 100 / (hi - lo)
    rows = []
    for i, pair in enumerate(zip(*series), 1):
        line = [f'<div class="pair"><span>第 {i} 轮</span>']
        for color, value in zip(("t", "b"), pair):
            width = abs(value) * 100 / (hi - lo)
            start = origin if value >= 0 else origin - width
            zero = f'<em style="left:{origin:.5f}%"></em>' if lo < 0 else ""
            line.append(f'<div class="track"><i class="{color}" style="left:{start:.5f}%;'
                        f'width:{width:.5f}%"></i>{zero}</div><strong class="{color}">{fmt(value)}</strong>')
        rows.append("".join(line) + "</div>")
    return f"""<article>
      <div class="caption"><h2>{name}</h2><span>{detail}</span></div>
      <div class="summary"><small>中位数<br>ns/次</small>
        <div class="t"><label>LUDP</label><b>{fmt(mids[0])}</b></div>
        <div class="b"><label>uftrace-ret</label><b>{fmt(mids[1])}</b></div>
      </div>
      <div class="delta"><strong>{description}</strong><span>LUDP 增量较低 {lower} / 5 轮</span></div>
      <div class="legend"><span>每轮增量 · ns/次</span><span>统一刻度　{lo:g} 至 {hi:g}</span></div>
      {''.join(rows)}
    </article>"""


def page(getpid, six):
    if getpid.resolve() == six.resolve() or getpid.samefile(six):
        raise ValueError("两组输入必须来自不同负载")
    g, s = read_run(getpid, "getpid"), read_run(six, "six")
    if g[0] != s[0]:
        raise ValueError("两组数据的实验批次、内核、工具、源码或 CPU 配置不一致")
    all_values = [v for measurement in (g, s) for series in measurement[1] for v in series]
    step = 10 ** math.floor(math.log10(max(1, max(map(abs, all_values))))) / 5
    lo = min(0, math.floor(min(all_values) / step) * step)
    hi = max(step, math.ceil(max(all_values) / step) * step)
    kind = "历史实测　·　" if any("历史实测" in p.resolve().parts for p in (getpid, six)) else ""
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>同机对照 · 五轮调用开销</title><style>{STYLE}</style></head>
<body><main><header><div>
  <p class="kicker">{kind}同机对照　/　Linux x86_64　·　{html.escape(g[0][0])}</p>
  <h1>采集相同业务字段时的单次额外开销</h1></div>
  <div class="tools"><span class="t"><i class="t"></i>LUDP</span>
  <span class="b"><i class="b"></i>uftrace-ret</span></div>
</header><div class="panels">
{panel("getpid", "无参数函数 · 采集返回值", g, lo, hi)}
{panel("six", "采集六个整数参数与返回值", s, lo, hi)}
</div><footer><p><b>每轮预热 1 万次，计时 100 万次。</b>先减去同轮无探针基线，再取 5 轮增量的中位数。</p>
<p>仅计调用循环，启动和报告生成不计入开销。</p></footer></main></body></html>"""


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("getpid", type=Path, help="getpid 的 summary.json")
    cli.add_argument("six", type=Path, help="six 的 summary.json")
    cli.add_argument("output", type=Path, help="新建或更新的 .html 文件")
    args = cli.parse_args()
    try:
        if args.output.suffix.lower() != ".html" or args.output.is_symlink():
            raise ValueError("输出必须是 .html 文件，且不能为符号链接")
        if args.output.exists() and any(args.output.samefile(p) for p in (args.getpid, args.six)):
            raise ValueError("输出不得覆盖输入")
        result = page(args.getpid, args.six)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result, encoding="utf-8")
    except (OSError, KeyError, ValueError, OverflowError, TypeError) as exc:
        print(f"无法生成对照图，{exc}", file=sys.stderr)
        return 1
    print("五轮增量和中位数复算通过。")
    print(args.output.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
