// Real finite round stocks per course; a stable local metric bond.
// The left wall datum is fixed; narrow remainder merges into last stock.
// Adjacent courses are shifted by half a stock, not a repeated UV pattern.
import {stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
const PERIOD=1.48,MIN=.35,EPS=1e-7;
export function planLogStocks(id,width,row){
 if(typeof id!=='string'||!id||!Number.isFinite(width)||width<.35||width>12||!Number.isInteger(row)||row<0||row>40)throw Error('LOG_STOCK_BOND_WAIT');
 const cuts=[0],first=(row%2?.5:1)*PERIOD;
 for(let j=0;j<12;j++){
  const jitter=(stableSubpartSeed(id,'stock-'+row+'-'+j,'log_bond')-.5)*.12,u=first+j*PERIOD+jitter;
  if(u>=width-MIN-EPS)break;
  if(u-cuts.at(-1)>=MIN)cuts.push(u);
 }
 cuts.push(width);
 return cuts.slice(1).map((u1,i)=>({stock:i,u0:cuts[i],u1,seamStart:i>0,seamEnd:i<cuts.length-2}));
}
