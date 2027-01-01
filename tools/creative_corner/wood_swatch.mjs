import {ClampToEdgeWrapping,DataTexture,LinearFilter,LinearMipmapLinearFilter,RedFormat,RepeatWrapping} from 'three';
import {createSwatchContract} from '../swatch/swatch_resource_contract.mjs';
import {endGrain,sideGrain} from './wood_swatch_data.mjs';

const SIZE=128;
function decode(value){
  if(typeof value!=='string')return null;
  try{
    const data=Uint8Array.from(atob(value),c=>c.charCodeAt(0));
    return data.length===SIZE*SIZE?data:null;
  }catch{return null;}
}

export function createWoodSwatch(side=sideGrain,end=endGrain){
  const layers=[decode(side),decode(end)];
  const resources=layers.map((values,layerIndex)=>createSwatchContract({
    swatchId:layerIndex?'ambientcg-tree-end-004':'ambientcg-wood-080',materialRole:'wood',
    colorSpace:'linear',sizePx:SIZE,layerIndex,layerCount:2,
    assetPresent:[side,end][layerIndex]!==null,assetValid:values!==null,
  }));
  const available=resources.every(resource=>!resource.useLegacyProcedural);
  const textures=available?layers.map((data,index)=>{
    const texture=new DataTexture(data,SIZE,SIZE,RedFormat);
    texture.name=resources[index].swatchId;
    texture.wrapS=texture.wrapT=index?ClampToEdgeWrapping:RepeatWrapping;
    texture.magFilter=LinearFilter;
    texture.minFilter=LinearMipmapLinearFilter;
    texture.generateMipmaps=true;
    texture.needsUpdate=true;
    return texture;
  }):[];
  const uniforms={uWoodSwatchMix:{value:0},uWoodSide:{value:textures[0]??null},uWoodEnd:{value:textures[1]??null}};
  let disposed=false;
  return {
    available,uniforms,
    setEnabled(on){
      if(typeof on!=='boolean')throw TypeError('INVALID_WOOD_SWATCH_TOGGLE');
      uniforms.uWoodSwatchMix.value=Number(on&&available&&!disposed);
      return uniforms.uWoodSwatchMix.value===1;
    },
    dispose(){
      if(disposed)return;
      disposed=true;
      uniforms.uWoodSwatchMix.value=0;
      for(const texture of textures)texture.dispose();
    },
  };
}
