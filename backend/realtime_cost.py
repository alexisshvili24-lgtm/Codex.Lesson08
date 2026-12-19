"""Yandex Speech Realtime DeepSeek V4 Flash, RUB incl. VAT. Estimates only."""
from decimal import Decimal as D
from dataclasses import replace
from uuid import uuid5, NAMESPACE_URL

from .contracts import Cost

TARIFF="https://yandex.cloud/ru/docs/ai-studio/pricing"
MODEL="speech-realtime-deepseek-v4-flash"


def token_cost(usage):
    if not isinstance(usage,dict):
        return None
    incoming=usage.get("input_tokens")
    outgoing=usage.get("output_tokens")
    inputs=usage.get("input_token_details") or {}
    outputs=usage.get("output_token_details") or {}
    if not isinstance(inputs,dict) or not isinstance(outputs,dict):
        return None
    cached=inputs.get("cached_tokens") or 0
    tools=inputs.get("tool_tokens") or 0
    text_out=outputs.get("text_tokens")
    if text_out is None and not outputs.get("audio_tokens"):
        text_out=outgoing
    values=(incoming,outgoing,cached,tools,text_out)
    if any(type(n) is not int or not 0<=n<=10**9 for n in values):
        return None
    if cached+tools>incoming or text_out>outgoing:
        return None
    # Cached tokens are already part of input_tokens. No separate tool
    # breakdown in some responses: use ordinary input rate for the remainder.
    return {"input":incoming-cached-tools,"cache":cached,"tools":tools,"output":text_out}


class RealtimeMeter:
    def __init__(self,settings,call,key_id,rate):
        self.settings,self.call,self.key_id,self.rate=settings,call,key_id,rate
        self.seen=set()
        self.pending=set()
        self.received=self.sent=0
        self.missing=0

    def audio_cost(self):
        return ((D(self.sent)*D("0.0264")+D(self.received)*D("0.0203"))/(2*self.rate)).quantize(D("0.00000001"))

    def finish_response(self,response):
        ident=response.get("id")
        if not isinstance(ident,str) or not ident or ident in self.seen:
            return False
        self.seen.add(ident)
        self.pending.discard(ident)
        counts=token_cost(response.get("usage"))
        if counts is None:
            self.missing+=1
            return False
        rates={"input":"0.30","cache":"0.075","tools":"0.075","output":"0.50"}
        amount=sum(D(rates[k])*v for k,v in counts.items())/1000
        key=uuid5(NAMESPACE_URL,self.call.call_id+"/"+ident).hex
        self.settings.record_usage(replace(self.call,call_id=key),key_id=self.key_id,
            role="llm",model="yandex/"+MODEL,provider="yandex",status="ok",
            cost=Cost("estimated",amount,"realtime_text",D(sum(counts.values())),"tokens",TARIFF))
        self.settings.db.journal.write(level="INFO",component="yandex_live",operation="pricing",
            step="response",context=self.call,result="estimated",response={"response_id":ident,
            "tokens":counts,"rub":str(amount)})
        return True

    def close(self):
        incomplete=self.missing+len(self.pending)
        if self.sent or self.received:
            cost=Cost("estimated",self.audio_cost(),"realtime_audio",
                      D(self.sent+self.received)/(2*self.rate),"seconds",TARIFF)
            self.settings.finish_attempt(self.call,cost,"ok")
            if incomplete:
                self.settings.record_usage(replace(self.call,call_id=uuid5(NAMESPACE_URL,self.call.call_id+"/missing").hex),
                    key_id=self.key_id,role="llm",model="yandex/"+MODEL,provider="yandex",status="unknown",
                    cost=Cost("unknown",None,"realtime_missing",D(incomplete),"responses"))
        else:
            self.settings.finish_attempt(self.call,Cost("unknown",None,"realtime_usage_unpriced"),"unknown")
        self.settings.db.journal.write(level="INFO",component="yandex_live",operation="pricing",
            step="audio",context=self.call,result="estimated",response={"input_bytes":self.sent,
            "output_bytes":self.received,"rate":self.rate,"rub":str(self.audio_cost()),"missing":incomplete})
