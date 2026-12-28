#!/usr/bin/env python3
"""BOM 采购核价 Agent 原型（嘉立创EDA AI生态热身赛）。

读一份 BOM CSV + 一份器件目录 JSON，输出核价表 CSV 和风险摘要 Markdown。
当前目录是示例数据；立项通过后把 load_catalog 换成嘉立创EDA CLI / 真实查询即可，
后面的核价、风险标注、替代推荐逻辑不用改。
"""
import argparse, csv, json, sys
from pathlib import Path

def load_bom(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        out.append({
            "位号": (r.get("位号") or r.get("designator") or "").strip(),
            "型号": (r.get("型号") or r.get("part") or "").strip(),
            "封装": (r.get("封装") or r.get("package") or "").strip(),
            "数量": int(float(r.get("数量") or r.get("qty") or 1)),
        })
    return out

def load_catalog(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def price_for(entry, qty):
    """阶梯价：取满足数量的最高一档。"""
    best = None
    for min_qty, unit in sorted(entry.get("阶梯价", [])):
        if qty >= min_qty:
            best = unit
    return best if best is not None else entry.get("阶梯价", [[1, 0]])[0][1]

def assess(bom, catalog, boards=1):
    rows, risks = [], []
    total = 0.0
    for item in bom:
        need = item["数量"] * boards
        entry = catalog.get(item["型号"])
        if entry is None:
            rows.append({**item, "需求量": need, "单价": "", "小计": "",
                         "库存": "未查到", "交期天": "", "风险": "目录里没有这个型号，先人工确认", "替代建议": ""})
            risks.append(f"{item['位号']} {item['型号']}：目录里没有，先人工确认，不要猜。")
            continue
        unit = price_for(entry, need)
        subtotal = round(unit * need, 2)
        total += subtotal
        flags = []
        if entry["库存"] < need:
            flags.append(f"库存不够（要{need}，只有{entry['库存']}）")
        elif entry["库存"] < need * 3:
            flags.append("库存偏低")
        if entry["交期天"] >= 14:
            flags.append(f"交期长（{entry['交期天']}天）")
        alt = entry.get("替代", "")
        if flags and alt:
            alt_text = f"可考虑 {alt}（{entry.get('替代理由', '换前人工确认参数')}）"
        else:
            alt_text = ""
        if flags:
            risks.append(f"{item['位号']} {item['型号']}：" + "；".join(flags) + (f"。{alt_text}" if alt_text else ""))
        rows.append({**item, "需求量": need, "单价": unit, "小计": subtotal,
                     "库存": entry["库存"], "交期天": entry["交期天"],
                     "风险": "；".join(flags) or "无", "替代建议": alt_text})
    return rows, risks, round(total, 2)

def main():
    ap = argparse.ArgumentParser(description="BOM 核价：生成核价表和风险摘要")
    ap.add_argument("--bom", default="sample_bom.csv")
    ap.add_argument("--catalog", default="sample_catalog.json")
    ap.add_argument("--boards", type=int, default=10, help="做几块板")
    ap.add_argument("--out-dir", default="output")
    args = ap.parse_args()

    bom = load_bom(args.bom)
    catalog = load_catalog(args.catalog)
    rows, risks, total = assess(bom, catalog, args.boards)

    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    fields = ["位号", "型号", "封装", "数量", "需求量", "单价", "小计", "库存", "交期天", "风险", "替代建议"]
    with open(out / "核价表.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)

    summary = [
        "# BOM 核价风险摘要", "",
        f"- 做 {args.boards} 块板，物料总价（示例数据）：¥{total}",
        f"- 共 {len(rows)} 种料，其中 {len(risks)} 种有风险", "",
        "## 风险料（下单前先处理）", "",
    ] + ([f"- {r}" for r in risks] or ["- 无"]) + [
        "", "> 价格/库存为示例数据，只验证流程；真实数据等立项通过后接嘉立创查询。",
    ]
    (out / "风险摘要.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"完成：{len(rows)} 种料，总价 ¥{total}，风险 {len(risks)} 种 -> {out}/核价表.csv, {out}/风险摘要.md")

if __name__ == "__main__":
    main()
