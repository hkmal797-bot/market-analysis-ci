from __future__ import annotations

import sys
from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)


def patch_file(root: Path, relative: str, edits: list[tuple[str, str, str]]) -> None:
    path = root / relative
    source = path.read_text(encoding="utf-8")
    for old, new, label in edits:
        source = replace_once(source, old, new, label)
    path.write_text(source, encoding="utf-8", newline="\n")
    print(f"PATCHED {relative}")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply_patch.py <private-source-root>")
    root = Path(sys.argv[1]).resolve()

    patch_file(root, "tools/autonomous_paper_trader_v638.py", [
        (
            "import time\nfrom threading import RLock\n",
            "import math\nimport time\nfrom datetime import datetime, timedelta, timezone\nfrom threading import RLock\n",
            "V638 imports",
        ),
        (
            "    def start(self):\n        entitlement = self.check_market_data_entitlement()\n",
            """    def _mock_sample(self):
        \"\"\"Return an in-memory synthetic preview; never represents provider data.\"\"\"
        now = self._now()
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            now = datetime.now(timezone.utc)
        latest = now.astimezone(timezone.utc).replace(second=0, microsecond=0)
        latest = latest.replace(minute=(latest.minute // 5) * 5) - timedelta(minutes=5)
        rows = []
        bars_by_symbol = {}
        for index, symbol in enumerate(self._symbols):
            base = 85.0 + (index * 31.0)
            bars = []
            for bar_index in range(120):
                stamp = latest - timedelta(minutes=5 * (119 - bar_index))
                wave = math.sin((stamp.timestamp() / 300.0 + index) / 8.0) * 1.5
                drift = bar_index * 0.012
                close = base + wave + drift
                prior = base + math.sin(((stamp.timestamp() / 300.0) - 1 + index) / 8.0) * 1.5 + max(0, bar_index - 1) * 0.012
                bars.append({
                    "timestamp_utc": stamp.isoformat().replace("+00:00", "Z"),
                    "open": f"{prior:.4f}",
                    "high": f"{max(prior, close) + 0.035:.4f}",
                    "low": f"{min(prior, close) - 0.035:.4f}",
                    "close": f"{close:.4f}",
                    "volume": 100000 + (bar_index * 137) + (index * 911),
                })
            bars_by_symbol[symbol] = bars
            rows.append({
                "symbol": symbol,
                "bar_count": len(bars),
                "latest_price": bars[-1]["close"],
                "latest_timestamp_utc": bars[-1]["timestamp_utc"],
            })
        return {
            "schema": "MOCK_MARKET_DATA_V638",
            "provider": "MOCK",
            "status": "MOCK_DATA_READY",
            "data_is_synthetic": True,
            "interval": "5m",
            "bar_count_per_symbol": 120,
            "latest_timestamp_utc": latest.isoformat().replace("+00:00", "Z"),
            "symbols": rows,
            "bars_by_symbol": bars_by_symbol,
            "raw_bars_persisted": False,
            \"source_verified\": False,
            \"dataset_admitted\": False,
            \"paper_order_submission_enabled\": False,
            \"live_trading_enabled\": False,
        }

    def _mock_result(self, entitlement):
        sample = self._mock_sample()
        return {
            \"schema\": SCHEMA,
            \"status\": \"MOCK_DATA_READY\",
            \"market_data_mode\": \"MOCK\",
            \"market_data_provider\": \"MOCK\",
            \"market_data_label\": \"بيانات تجريبية (Mock)\",
            \"mock_sample\": sample,
            \"market_data_entitlement\": dict(entitlement),
            \"paper_only\": True,
            \"paper_orders_submitted\": 0,
            \"paper_order_submission_enabled\": False,
            \"live_trading_enabled\": False,
        }

    def start(self):
        entitlement = self.check_market_data_entitlement()
""",
            "V638 mock sample helpers",
        ),
        (
            """        if entitlement.get(\"websocket_included\") is not True:
            self._operator_enabled = False
            self._last_cycle_result = self._waiting_result(entitlement)
            return {
                \"schema\": SCHEMA,
                \"status\": self._last_cycle_result[\"status\"],
                \"running\": False,
                \"market_data_entitlement\": entitlement,
                \"paper_order_submission_enabled\": False,
                \"live_trading_enabled\": False,
            }
        result = super().start()
""",
            """        if entitlement.get(\"websocket_included\") is not True:
            self._operator_enabled = False
            try:
                super().stop()
            except Exception:
                pass
            result = self._mock_result(entitlement)
            self._last_cycle_result = result
            return {**result, \"running\": False}
        result = super().start()
""",
            "V638 mock start fallback",
        ),
        (
            """        if entitlement.get(\"websocket_included\") is not True:
            self._operator_enabled = False
            self._last_cycle_result = self._waiting_result(entitlement)
            return {
                \"schema\": SCHEMA,
                \"status\": self._last_cycle_result[\"status\"],
                \"cycle_executed\": False,
                \"market_data_entitlement\": entitlement,
                \"paper_order_submission_enabled\": False,
                \"live_trading_enabled\": False,
            }
        result = super().run_once()
""",
            """        if entitlement.get(\"websocket_included\") is not True:
            self._operator_enabled = False
            try:
                super().stop()
            except Exception:
                pass
            result = self._mock_result(entitlement)
            self._last_cycle_result = result
            return {**result, \"cycle_executed\": False}
        result = super().run_once()
""",
            "V638 mock run-once fallback",
        ),
        (
            """        if entitlement.get(\"websocket_included\") is not True:
            self._last_cycle_result = self._waiting_result(entitlement)
            return self._last_cycle_result
        result = super()._run_cycle()
""",
            """        if entitlement.get(\"websocket_included\") is not True:
            try:
                self.feed.purge()
            except Exception:
                pass
            self._last_cycle_result = self._mock_result(entitlement)
            return self._last_cycle_result
        result = super()._run_cycle()
""",
            "V638 scheduled mock fallback",
        ),
        (
            """    def status(self):
        result = super().status()
        with self._entitlement_lock:
""",
            """    def status(self):
        entitlement = self.check_market_data_entitlement()
        result = super().status()
        with self._entitlement_lock:
""",
            "V638 status entitlement refresh",
        ),
        (
            """        result[\"schema\"] = SCHEMA
        result[\"market_data_entitlement\"] = entitlement
        result[\"paper_order_submission_enabled\"] = False
        result[\"live_trading_enabled\"] = False
        return result
""",
            """        result[\"schema\"] = SCHEMA
        result[\"market_data_entitlement\"] = entitlement
        result[\"paper_order_submission_enabled\"] = False
        result[\"live_trading_enabled\"] = False
        if entitlement.get(\"websocket_included\") is True:
            result[\"market_data_mode\"] = \"EODHD\"
            result[\"market_data_label\"] = \"EODHD Intraday\"
        else:
            sample = self._mock_sample()
            result[\"market_data_mode\"] = \"MOCK\"
            result[\"market_data_provider\"] = \"MOCK\"
            result[\"market_data_label\"] = \"بيانات تجريبية (Mock)\"
            result[\"mock_sample\"] = sample
            result[\"feed\"] = sample
            result[\"data_is_synthetic\"] = True
            result[\"source_verified\"] = False
            result[\"dataset_admitted\"] = False
        return result
""",
            "V638 status mock marker",
        ),
    ])

    patch_file(root, "tools/alpaca_paper_execution_v626.py", [
        (
            """      qty=order.get(\"qty\"),filled_qty=order.get(\"filled_qty\"),filled_avg_price=order.get(\"filled_avg_price\"))
""",
            """      qty=order.get(\"qty\"),filled_qty=order.get(\"filled_qty\"),filled_avg_price=order.get(\"filled_avg_price\"),
      provider_submitted_at=order.get(\"submitted_at\"),provider_filled_at=order.get(\"filled_at\"),
      provider_updated_at=order.get(\"updated_at\"))
""",
            "Alpaca lookup timestamps",
        ),
        (
            """                           filled_qty=existing.get(\"filled_qty\"),filled_avg_price=existing.get(\"filled_avg_price\"))
""",
            """                           filled_qty=existing.get(\"filled_qty\"),filled_avg_price=existing.get(\"filled_avg_price\"),
                           provider_submitted_at=existing.get(\"submitted_at\"),provider_filled_at=existing.get(\"filled_at\"),
                           provider_updated_at=existing.get(\"updated_at\"))
""",
            "Alpaca duplicate receipt timestamps",
        ),
        (
            """                       filled_avg_price=receipt.get(\"filled_avg_price\"),
                       estimated_notional_usd=str(notional),paper_order_submission_enabled=True)
""",
            """                       filled_avg_price=receipt.get(\"filled_avg_price\"),
                       provider_submitted_at=receipt.get(\"submitted_at\"),provider_filled_at=receipt.get(\"filled_at\"),
                       provider_updated_at=receipt.get(\"updated_at\"),
                       estimated_notional_usd=str(notional),paper_order_submission_enabled=True)
""",
            "Alpaca submit receipt timestamps",
        ),
    ])

    patch_file(root, "tools/autonomous_paper_decision_cycle_v631.py", [
        (
            "import csv,hashlib,io\nfrom datetime import datetime,timezone\nfrom decimal import Decimal\n",
            "import csv,hashlib,io,json,os\nfrom datetime import datetime,timezone\nfrom decimal import Decimal, InvalidOperation\n",
            "V631 imports",
        ),
        (
            """def run_autonomous_paper_decision_cycle_v631(*,feed_result,symbols,mic_code,now_utc,acknowledgements,
""",
            """def _append_execution_comparison_v631(*, ledger, pending, result):
    \"\"\"Persist one final decision-versus-Alpaca-fill comparison per order.\"\"\"
    try:
        if not isinstance(pending, dict) or pending.get(\"execution_comparison_logged\") is True:
            return None
        if pending.get(\"terminal\") is not True:
            return None
        order = pending.get(\"order\")
        if not isinstance(order, dict):
            return None
        raw_filled = result.get(\"filled_qty\") if isinstance(result, dict) else None
        filled_qty = Decimal(str(raw_filled or pending.get(\"processed_filled_qty\", \"0\")))
        if not filled_qty.is_finite() or filled_qty <= 0:
            return None
        decision_price = Decimal(str(order.get(\"decision_price\") or order.get(\"reference_price\")))
        execution_price = Decimal(str(result.get(\"filled_avg_price\")))
        if (not decision_price.is_finite() or decision_price <= 0
                or not execution_price.is_finite() or execution_price <= 0):
            return None
        delta = execution_price - decision_price
        execution_timestamp = result.get(\"provider_filled_at\") or result.get(\"provider_updated_at\")
        timestamp_source = (
            \"ALPACA_FILLED_AT\" if result.get(\"provider_filled_at\")
            else \"ALPACA_UPDATED_AT\" if result.get(\"provider_updated_at\")
            else \"NOT_REPORTED_BY_ALPACA\"
        )
        record = {
            \"schema\": \"PAPER_EXECUTION_COMPARISON_V1\",
            \"client_order_id\": order.get(\"client_order_id\"),
            \"provider_order_id\": result.get(\"provider_order_id\"),
            \"symbol\": order.get(\"symbol\"),
            \"side\": order.get(\"side\"),
            \"market_data_mode\": order.get(\"market_data_mode\", \"EODHD\"),
            \"decision_price\": str(decision_price),
            \"decision_timestamp_utc\": order.get(\"decision_timestamp_utc\") or pending.get(\"signal_bar_timestamp\"),
            \"execution_price\": str(execution_price),
            \"execution_timestamp_utc\": execution_timestamp,
            \"execution_timestamp_source\": timestamp_source,
            \"filled_qty\": str(filled_qty),
            \"price_difference\": str(delta),
            \"price_difference_percent\": str((delta / decision_price) * Decimal(\"100\")),
            \"provider_status\": pending.get(\"provider_status\"),
            \"paper_only\": True,
            \"live_trading_enabled\": False,
        }
        ledger_path = getattr(ledger, \"path\", None)
        if not isinstance(ledger_path, (str, os.PathLike)):
            return None
        log_path = os.fspath(ledger_path) + \".execution-comparisons.jsonl\"
        os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
        with open(log_path, \"a\", encoding=\"utf-8\", newline=\"\\n\") as handle:
            handle.write(json.dumps(record, sort_keys=True, separators=(\",\", \":\"), allow_nan=False) + \"\\n\")
            handle.flush()
        pending[\"execution_comparison_logged\"] = True
        pending[\"execution_comparison\"] = record
        return record
    except (OSError, InvalidOperation, TypeError, ValueError, ArithmeticError):
        return None


def run_autonomous_paper_decision_cycle_v631(*,feed_result,symbols,mic_code,now_utc,acknowledgements,
""",
            "V631 execution comparison logger",
        ),
        (
            """        _apply_provider_result(state,symbol,pending,result);reconciled+=1
""",
            """        _apply_provider_result(state,symbol,pending,result)
        _append_execution_comparison_v631(ledger=ledger, pending=pending, result=result or {})
        reconciled+=1
""",
            "V631 reconcile execution comparison",
        ),
        (
            """        order={\"symbol\":symbol,\"side\":side,\"qty\":risk[\"qty\"],\"type\":\"market\",\"time_in_force\":\"day\",
          \"client_order_id\":\"mai-v631-\"+digest,\"reference_price\":risk[\"reference_price\"],
          \"estimated_notional_usd\":risk[\"estimated_notional_usd\"]}
""",
            """        broker_order={\"symbol\":symbol,\"side\":side,\"qty\":risk[\"qty\"],\"type\":\"market\",\"time_in_force\":\"day\",
          \"client_order_id\":\"mai-v631-\"+digest,\"reference_price\":risk[\"reference_price\"],
          \"estimated_notional_usd\":risk[\"estimated_notional_usd\"]}
        order={**broker_order,\"decision_price\":risk[\"reference_price\"],
          \"decision_timestamp_utc\":bar_timestamp,\"market_data_mode\":feed_result.get(\"market_data_mode\",\"EODHD\")}
""",
            "V631 decision metadata",
        ),
        (
            """        try:result=submitter(order=order,max_order_notional_usd=risk[\"max_order_notional_usd\"],authorization=auth,credential_loader=credential_loader)
""",
            """        try:result=submitter(order=broker_order,max_order_notional_usd=risk[\"max_order_notional_usd\"],authorization=auth,credential_loader=credential_loader)
""",
            "V631 broker payload excludes local metadata",
        ),
        (
            """        summary[\"orders\"].append({\"symbol\":symbol,\"side\":side,\"status\":status,\"client_order_id\":order[\"client_order_id\"]})
""",
            """        summary[\"orders\"].append({\"symbol\":symbol,\"side\":side,\"status\":status,\"client_order_id\":order[\"client_order_id\"],
          \"decision_price\":order[\"decision_price\"],\"decision_timestamp_utc\":order[\"decision_timestamp_utc\"]})
""",
            "V631 decision summary",
        ),
        (
            """            state[\"pending_orders\"][symbol]=record;_apply_provider_result(state,symbol,record,result)
""",
            """            state[\"pending_orders\"][symbol]=record
            _apply_provider_result(state,symbol,record,result)
            _append_execution_comparison_v631(ledger=ledger, pending=record, result=result)
""",
            "V631 initial receipt comparison",
        ),
    ])

    patch_file(root, "tools/local_server.py", [
        (
            """            if request_path == \"/api/autonomous-paper-trader/status\":
""",
            """            if request_path == \"/api/autonomous-paper/execution-comparison\":
                items = []
                if autonomous_paper_ledger_path_v640 is not None:
                    log_path = Path(str(autonomous_paper_ledger_path_v640) + \".execution-comparisons.jsonl\")
                    if log_path.is_file():
                        try:
                            lines = log_path.read_text(encoding=\"utf-8\").splitlines()[-25:]
                            for line in reversed(lines):
                                try:
                                    item = json.loads(line)
                                except (TypeError, ValueError):
                                    continue
                                if isinstance(item, dict):
                                    items.append(item)
                        except OSError:
                            items = []
                payload = {
                    \"schema\": \"PAPER_EXECUTION_COMPARISON_LOG_V1\",
                    \"items\": items,
                    \"paper_only\": True,
                    \"live_trading_enabled\": False,
                }
                body = json.dumps(payload, sort_keys=True, separators=(\",\", \":\"), ensure_ascii=False).encode(\"utf-8\")
                self._send(200, body, \"application/json; charset=utf-8\")
                return
            if request_path == \"/api/autonomous-paper-trader/status\":
""",
            "local execution comparison API",
        ),
    ])

    patch_file(root, "apps/research-command-center/index.html", [
        (
            """  </section>

  <div class=\"grid\">
   <article class=\"card\"><span class=\"label\">المحرك البحثي</span>""",
            """  </section>

  <article class=\"card wide\" id=\"execution-comparison-v1-card\" aria-live=\"polite\">
   <div class=\"section-head\"><div><h2>سجل فرق قرار وتنفيذ Alpaca</h2><p class=\"description\">سعر ووقت القرار مقابل متوسط سعر ووقت التعبئة الفعلي في Alpaca Paper.</p></div><span class=\"updated\">Paper فقط</span></div>
   <div class=\"rows\" id=\"execution-comparison-v1\"><div class=\"empty\">لا توجد تعبئة ورقية مسجلة بعد.</div></div>
  </article>

  <div class=\"grid\">
   <article class=\"card\"><span class=\"label\">المحرك البحثي</span>""",
            "dashboard execution comparison card",
        ),
        (
            """ const setStatus=(label,kind,note)=>{
  status.textContent=label;status.className=\"status \"+kind;
  if(note)state.textContent=note;
 };
 async function refresh(){
""",
            """ let currentMarketDataModeV638=\"EODHD\";
 const setStatus=(label,kind,note)=>{
  status.textContent=label;status.className=\"status \"+kind;
  if(note)state.textContent=note;
 };
 async function refreshExecutionComparisonV1(){
  const container=document.getElementById(\"execution-comparison-v1\");
  if(!container)return;
  try{
   const response=await fetch(\"/api/autonomous-paper/execution-comparison\",{cache:\"no-store\"});
   const data=await response.json();
   if(!response.ok)throw Error(data.error||(\"HTTP \"+response.status));
   const items=Array.isArray(data.items)?data.items:[];
   container.replaceChildren();
   if(!items.length){
    const empty=document.createElement(\"div\");empty.className=\"empty\";
    empty.textContent=\"لا توجد تعبئة ورقية مسجلة بعد.\";container.appendChild(empty);return;
   }
   items.slice(0,10).forEach(item=>{
    const row=document.createElement(\"div\");row.className=\"entry\";
    const head=document.createElement(\"div\");head.className=\"entry-head\";
    const name=document.createElement(\"span\");name.className=\"entry-name\";
    name.textContent=(item.symbol||\"—\")+\" · \"+(item.side||\"—\").toUpperCase()+\" · \"+(item.provider_status||\"FILLED\");
    const detail=document.createElement(\"div\");detail.className=\"entry-meta\";
    detail.textContent=\"القرار: $\"+(item.decision_price||\"—\")+\" · \"+(item.decision_timestamp_utc||\"وقت القرار غير متاح\")
     +\" ← التنفيذ: $\"+(item.execution_price||\"—\")+\" · \"+(item.execution_timestamp_utc||\"وقت التعبئة غير متاح\")
     +\" · الفرق: \"+(item.price_difference||\"—\");
    head.appendChild(name);row.appendChild(head);row.appendChild(detail);container.appendChild(row);
   });
  }catch(error){
   container.textContent=\"تعذر قراءة سجل مقارنة التنفيذ حالياً.\";
  }
 }
 async function refresh(){
""",
            "dashboard execution comparison renderer",
        ),
        (
            """   const feedQuality=data.eodhd_feed_quality||{};
   const put=(id,value)=>{const node=$(id);if(node)node.textContent=value;};
   const entitlementLabel=entitlement.status===\"NOT_INCLUDED\"?\"EODHD · البث غير مشمول بالخطة\":entitlement.status===\"UNKNOWN\"||entitlement.status===\"ACCOUNT_NOT_CONNECTED\"?\"EODHD · صلاحية البث غير مؤكدة\":readiness.eodhd&&readiness.eodhd.configured===true?\"EODHD · المفتاح محفوظ\":\"EODHD · بانتظار المفتاح\";
   put(\"v636-provider-state\",entitlementLabel);
   put(\"v636-cycle-state\",entitlement.status===\"NOT_INCLUDED\"?\"بانتظار صلاحية البث\":running?\"يعمل\":schedulerState===\"STOPPED\"?\"متوقف\":schedulerState);
   put(\"v636-cycle-note\",entitlement.status===\"NOT_INCLUDED\"?\"الخطة الحالية لا تتضمن WebSocket\":entitlement.status===\"UNKNOWN\"?\"تعذر إثبات صلاحية WebSocket\":cycle||\"بانتظار أول دورة تداول\");
   put(\"v636-universe-state\",selected||\"بانتظار المسح الأول\");
   put(\"v636-cash-state\",cash!==undefined&&Number.isFinite(Number(cash))?\"$\"+Number(cash).toFixed(2):\"—\");
   const provider=readiness.market_data_provider||data.market_data_provider||\"EODHD\";
   const providerIsEodhd=provider===\"EODHD\";
   const providerReady=readiness.eodhd;
   const providerLabel=\"EODHD\";
   const coverageLabel=\"تغطية EODHD ضمن نطاق الخطة والمصدر، وليست SIP موحداً\";
   const universeLabel=\"اختيار مرشحين تلقائياً من EODHD Screener\";
   const missing=[];
   if(!providerReady||providerReady.configured!==true)missing.push(\"مفتاح \"+providerLabel+\" غير محفوظ\");
   if(!readiness.alpaca_paper||readiness.alpaca_paper.configured!==true)missing.push(\"بيانات Alpaca Paper غير محفوظة\");
   if(running && feedQuality.ready!==true){
    const causes=(feedQuality.blockers||[]).slice(0,3).join(\" · \");
    setStatus(\"يعمل · ينتظر بيانات EODHD\",\"warn\",\"جودة البث: \"+(feedQuality.status||\"غير مؤكدة\")+\" · \"+(causes||\"بانتظار 120 شمعة متزامنة وحداثة البيانات.\")+\" · لن نعتبره جاهزاً قبل اجتياز فحص البيانات.\");
   }else if(running){
    setStatus(\"يعمل · بيانات EODHD جاهزة\",\"good\",providerLabel+\" · \"+coverageLabel+\" · \"+universeLabel+\" · \"+(selected?(\"الأسهم: \"+selected+\" · \"+(cycle||\"بانتظار الدورة\")+\" · الرصيد الافتراضي: $\"+(cash||\"50.00\")):\"ينتظر دورة السوق.\"));
   }else if(entitlement.status===\"NOT_INCLUDED\"){
    setStatus(\"البث غير مشمول بالخطة\",\"warn\",\"حساب EODHD صحيح، لكن الخطة الحالية لا تتضمن WebSocket. المتداول متوقف ولا ينفّذ دورات بيانات أو أوامر.\");
   }else if(entitlement.status===\"UNKNOWN\"||entitlement.status===\"ACCOUNT_NOT_CONNECTED\"){
    setStatus(\"صلاحية البث غير مؤكدة\",\"warn\",\"تعذر إثبات صلاحية WebSocket؛ سيبقى النظام متوقفًا بأمان.\");
   }else if(missing.length){
    setStatus(\"بانتظار إعداد الاتصال\",\"warn\",missing.join(\" · \"));
   }else{
    setStatus(\"متوقف\",\"warn\",schedulerState===\"STOPPED\"?\"الاتصال محفوظ. المتداول متوقف حتى تطلب تشغيله.\":schedulerState);
   }
   start.disabled=running;stop.disabled=!running;
""",
            """   const feedQuality=data.eodhd_feed_quality||{};
   const put=(id,value)=>{const node=$(id);if(node)node.textContent=value;};
   currentMarketDataModeV638=data.market_data_mode||\"EODHD\";
   const mockMode=currentMarketDataModeV638===\"MOCK\";
   const sample=data.mock_sample||{};
   if(mockMode){
    const symbols=(sample.symbols||[]).map(item=>item.symbol+\" $\"+item.latest_price).join(\" · \");
    put(\"v636-provider-state\",\"بيانات تجريبية (Mock)\");
    put(\"v636-cycle-state\",\"معاينة Mock جاهزة\");
    put(\"v636-cycle-note\",(sample.bar_count_per_symbol||120)+\" شمعة اصطناعية لكل سهم · \"+(sample.latest_timestamp_utc||\"\"));
    put(\"v636-universe-state\",symbols||selected||\"AAPL · MSFT · NVDA · AMZN · META\");
    put(\"v636-cash-state\",cash!==undefined&&Number.isFinite(Number(cash))?\"$\"+Number(cash).toFixed(2):\"$50.00\");
    setStatus(\"وضع البيانات التجريبية · Mock\",\"warn\",\"هذه أسعار اصطناعية للعرض والتحقق من الواجهة فقط، وليست أسعار سوق أو أدلة تداول. إرسال أوامر Paper يبقى مغلقاً حتى تثبت صلاحية EODHD الحية.\");
    start.disabled=true;stop.disabled=!running;
   }else{
    const entitlementLabel=entitlement.status===\"NOT_INCLUDED\"?\"EODHD · البث غير مشمول بالخطة\":entitlement.status===\"UNKNOWN\"||entitlement.status===\"ACCOUNT_NOT_CONNECTED\"?\"EODHD · صلاحية البث غير مؤكدة\":readiness.eodhd&&readiness.eodhd.configured===true?\"EODHD · المفتاح محفوظ\":\"EODHD · بانتظار المفتاح\";
    put(\"v636-provider-state\",entitlementLabel);
    put(\"v636-cycle-state\",entitlement.status===\"NOT_INCLUDED\"?\"بانتظار صلاحية البث\":running?\"يعمل\":schedulerState===\"STOPPED\"?\"متوقف\":schedulerState);
    put(\"v636-cycle-note\",entitlement.status===\"NOT_INCLUDED\"?\"الخطة الحالية لا تتضمن WebSocket\":entitlement.status===\"UNKNOWN\"?\"تعذر إثبات صلاحية WebSocket\":cycle||\"بانتظار أول دورة تداول\");
    put(\"v636-universe-state\",selected||\"بانتظار المسح الأول\");
    put(\"v636-cash-state\",cash!==undefined&&Number.isFinite(Number(cash))?\"$\"+Number(cash).toFixed(2):\"—\");
    const providerLabel=\"EODHD\";
    const coverageLabel=\"تغطية EODHD ضمن نطاق الخطة والمصدر، وليست SIP موحداً\";
    const universeLabel=\"اختيار مرشحين تلقائياً من EODHD Screener\";
    const missing=[];
    if(!readiness.eodhd||readiness.eodhd.configured!==true)missing.push(\"مفتاح \"+providerLabel+\" غير محفوظ\");
    if(!readiness.alpaca_paper||readiness.alpaca_paper.configured!==true)missing.push(\"بيانات Alpaca Paper غير محفوظة\");
    if(running && feedQuality.ready!==true){
     const causes=(feedQuality.blockers||[]).slice(0,3).join(\" · \");
     setStatus(\"يعمل · ينتظر بيانات EODHD\",\"warn\",\"جودة البث: \"+(feedQuality.status||\"غير مؤكدة\")+\" · \"+(causes||\"بانتظار 120 شمعة متزامنة وحداثة البيانات.\")+\" · لن نعتبره جاهزاً قبل اجتياز فحص البيانات.\");
    }else if(running){
     setStatus(\"يعمل · بيانات EODHD جاهزة\",\"good\",providerLabel+\" · \"+coverageLabel+\" · \"+universeLabel+\" · \"+(selected?(\"الأسهم: \"+selected+\" · \"+(cycle||\"بانتظار الدورة\")+\" · الرصيد الافتراضي: $\"+(cash||\"50.00\")):\"ينتظر دورة السوق.\"));
    }else if(entitlement.status===\"NOT_INCLUDED\"){
     setStatus(\"البث غير مشمول بالخطة\",\"warn\",\"حساب EODHD صحيح، لكن الخطة الحالية لا تتضمن WebSocket. المتداول متوقف ولا ينفّذ دورات بيانات أو أوامر.\");
    }else if(entitlement.status===\"UNKNOWN\"||entitlement.status===\"ACCOUNT_NOT_CONNECTED\"){
     setStatus(\"صلاحية البث غير مؤكدة\",\"warn\",\"تعذر إثبات صلاحية WebSocket؛ سيبقى النظام متوقفًا بأمان.\");
    }else if(missing.length){
     setStatus(\"بانتظار إعداد الاتصال\",\"warn\",missing.join(\" · \"));
    }else{
     setStatus(\"متوقف\",\"warn\",schedulerState===\"STOPPED\"?\"الاتصال محفوظ. المتداول متوقف حتى تطلب تشغيله.\":schedulerState);
    }
    start.disabled=running;stop.disabled=!running;
   }
""",
            "dashboard mock branch",
        ),
        (
            """  refreshPaperHealthV641(false);
""",
            """  refreshPaperHealthV641(false);
  refreshExecutionComparisonV1();
""",
            "dashboard execution log refresh",
        ),
        (
            """   const providerNode=$(\"v636-provider-state\");if(providerNode)providerNode.textContent=market.websocket_entitled===true?\"EODHD · البث متاح\":\"EODHD · البث غير متاح أو غير مؤكد\";
   const cycleNode=$(\"v636-cycle-state\");if(cycleNode)cycleNode.textContent=engine.running===true?(quality.ready===true?\"يعمل · البيانات جاهزة\":\"يعمل · ينتظر جودة بيانات EODHD\"):(result.status===\"WAITING_FOR_EODHD_REALTIME_DATA\"?\"بانتظار البث\":\"متوقف بأمان\");
   const cycleNote=$(\"v636-cycle-note\");if(cycleNote)cycleNote.textContent=quality.status||result.status||\"UNKNOWN\";
""",
            """   if(currentMarketDataModeV638!==\"MOCK\"){
    const providerNode=$(\"v636-provider-state\");if(providerNode)providerNode.textContent=market.websocket_entitled===true?\"EODHD · البث متاح\":\"EODHD · البث غير متاح أو غير مؤكد\";
    const cycleNode=$(\"v636-cycle-state\");if(cycleNode)cycleNode.textContent=engine.running===true?(quality.ready===true?\"يعمل · البيانات جاهزة\":\"يعمل · ينتظر جودة بيانات EODHD\"):(result.status===\"WAITING_FOR_EODHD_REALTIME_DATA\"?\"بانتظار البث\":\"متوقف بأمان\");
    const cycleNote=$(\"v636-cycle-note\");if(cycleNote)cycleNote.textContent=quality.status||result.status||\"UNKNOWN\";
   }
""",
            "health refresh preserves mock label",
        ),
    ])

    print("V675_MVP_PATCH_APPLIED")
    print("No test files were added or modified.")


if __name__ == "__main__":
    main()
