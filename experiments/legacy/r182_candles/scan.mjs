/** Read-only offline scan of sequenced ticks through the real R180 candle aggregation. */
import {createHash} from 'node:crypto';
import {SourceQuality} from '../r182_source/quality.mjs';
import {SequencedMinutes,GAP} from '../r182_offline/replay.mjs';
import {EventEvidenceBook,VERSION,POLICY} from './events.mjs';
export function scanEvents(config,ticks,onEvent=()=>{}){
 if(config.maxGapMs!==GAP||typeof onEvent!=='function')throw Error('SCAN_CONFIG');
 config=structuredClone(config);const quality=new SourceQuality(config),minutes=new SequencedMinutes(),book=new EventEvidenceBook(config.symbol),digest=createHash('sha256');let i=0,events=0;const counts={},bars={};
 for(const t of ticks){quality.push(t);while(i<config.sessions.length&&t.at>=config.sessions[i].end)i++;const s=config.sessions[i],session=s&&t.at>=s.start?i:null;
  const b=minutes.push(t,session);if(!b)continue;
  const r=book.push(b,t.at);for(const f of Object.keys(r.emitted))bars[f]=(bars[f]??0)+1;
  for(const e of r.events){const key=e.frame+':'+e.pattern;counts[key]=(counts[key]??0)+1;events++;digest.update(JSON.stringify(e)+'\n');onEvent(e);}
 }
 return {version:VERSION,policy:POLICY,source:config.source,symbol:config.symbol,bars,events,counts,eventSha256:digest.digest('hex'),sourceAudit:quality.finish(),qualified:false,ordersAuthorized:false};
}
