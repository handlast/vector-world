import * as THREE from "three";

// Continuous metre coordinates: the look lives on the original extrusion.
// In gameplay, sample this same kind of coordinates on the activation mesh.
export function facadeShaderMaterial(profile, materialTable, height, frontageScreen = null) {
  const roughness = id => materialTable[id*4]/255;
  const metalness = id => materialTable[id*4+1]/255;
  const material = new THREE.MeshStandardMaterial({
    color:profile.color, roughness:roughness(profile.wall),metalness:metalness(profile.wall),
  });
  const hasArcScreen = Boolean(frontageScreen);
  const screenRect = hasArcScreen
    ? new THREE.Vector4(frontageScreen.uRange[0], frontageScreen.uRange[1], frontageScreen.yRange[0], frontageScreen.yRange[1])
    : new THREE.Vector4(0, 0, 0, 0);
  const bezelU = hasArcScreen ? frontageScreen.bezelWidthM / frontageScreen.arcTotalLengthM : 0;
  const bezelY = hasArcScreen ? frontageScreen.bezelWidthM : 0;
  const screenRough = hasArcScreen ? roughness(frontageScreen.screenMaterialId) : roughness(profile.glass);
  const screenMetal = hasArcScreen ? metalness(frontageScreen.screenMaterialId) : metalness(profile.glass);

  material.onBeforeCompile=shader=>{
    Object.assign(shader.uniforms,{
      uFacHeight:{value:height},
      uFacPattern:{value:new THREE.Vector4(profile.style,profile.bay,profile.pitch,profile.base)},
      uFacAccent:{value:new THREE.Color(profile.accent)},
      uFacPBR:{value:new THREE.Vector4(roughness(profile.glass),metalness(profile.glass),roughness(profile.trim),metalness(profile.trim))},
      uScreenRect:{value:screenRect},
      uScreenMeta:{value:new THREE.Vector4(hasArcScreen ? 1 : 0, bezelU, bezelY, screenRough)},
      uScreenMetal:{value:screenMetal},
    });
    shader.vertexShader=shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vFacadePosition; varying vec3 vFacadeNormal;\nvarying vec2 vEdgeRange; varying vec4 vCornerTurns; varying vec2 vArcU; attribute vec2 facadeEdgeRange; attribute vec4 facadeCornerTurns; attribute vec2 facadeArcU;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvFacadePosition = (modelMatrix * vec4(position,1.)).xyz; vFacadeNormal = mat3(modelMatrix) * normal; vEdgeRange = facadeEdgeRange; vCornerTurns = facadeCornerTurns; vArcU = facadeArcU;");
    shader.fragmentShader=shader.fragmentShader.replace("#include <common>", `#include <common>
      varying vec3 vFacadePosition; varying vec3 vFacadeNormal;
      varying vec2 vEdgeRange; varying vec4 vCornerTurns; varying vec2 vArcU;
      uniform float uFacHeight; uniform vec4 uFacPattern; uniform vec3 uFacAccent; uniform vec4 uFacPBR;
      uniform vec4 uScreenRect; uniform vec4 uScreenMeta; uniform float uScreenMetal;
      float facSeed(vec2 p) { return fract(dot(fract(p*vec2(.067,.139)),vec2(14.59,46.1))); }
    `).replace("#include <color_fragment>", `#include <color_fragment>
      vec3 nF = normalize(vFacadeNormal);
      float horizontal = dot(vFacadePosition.xz, normalize(vec2(nF.z, -nF.x) + vec2(1e-5)));
      float y = vFacadePosition.y;
      vec2 grid = vec2(horizontal/uFacPattern.y, y/uFacPattern.z);
      vec2 uv = fract(grid), edge=min(uv,1.-uv);
      vec2 aa=clamp(fwidth(grid),vec2(.002),vec2(.22));
      float m = uFacPattern.x;
      float office=step(.5,m)*(1.-step(1.5,m));
      float street=step(1.5,m)*(1.-step(2.5,m));
      float station=step(2.5,m);
      float media=1.-step(.5,m);
      vec2 frame=vec2(mix(.10,.035,office),mix(.16,.055,office))+station*vec2(-.06,.02);
      float pane=smoothstep(frame.x-aa.x,frame.x+aa.x,edge.x)
              *smoothstep(frame.y-aa.y,frame.y+aa.y,edge.y);
      float seed=facSeed(floor(grid));
      float entry=1.-smoothstep(uFacPattern.w-.27,uFacPattern.w+.24,y);
      float cornice=1.-smoothstep(.13,.21,abs(y-uFacPattern.w));
      float shop=(1.-smoothstep(.12,.28,abs(fract(grid.x*.5)-.5))) * smoothstep(.28,.34,y);
      float groundPane=entry*smoothstep(.25,.55,y)*(1.-cornice)*max(shop,.50+.30*station);
      vec3 base=diffuseColor.rgb*(.88+.16*seed);
      vec3 glass=mix(vec3(.028,.052,.068),vec3(.19,.31,.39),seed*.72+office*.18);
      glass=mix(glass,uFacAccent*.36,station*.46);
      float officeBlind=office*smoothstep(.55,.59,uv.y)*step(.67,seed)*pane;
      glass=mix(glass,vec3(.42,.54,.57),officeBlind*.69);

      float useArcScreen = step(.5, uScreenMeta.x);
      float onArc = step(.95, vArcU.y) * useArcScreen;
      float aaU = clamp(fwidth(vArcU.x), .0008, .015);
      float aaY = clamp(fwidth(y), .02, .25);
      float inHouseU = smoothstep(uScreenRect.x-uScreenMeta.y-aaU, uScreenRect.x-uScreenMeta.y+aaU, vArcU.x)
                     * (1.-smoothstep(uScreenRect.y+uScreenMeta.y-aaU, uScreenRect.y+uScreenMeta.y+aaU, vArcU.x));
      float inHouseY = smoothstep(uScreenRect.z-uScreenMeta.z-aaY, uScreenRect.z-uScreenMeta.z+aaY, y)
                     * (1.-smoothstep(uScreenRect.w+uScreenMeta.z-aaY, uScreenRect.w+uScreenMeta.z+aaY, y));
      float arcHousing = onArc * inHouseU * inHouseY;
      float inDispU = smoothstep(uScreenRect.x-aaU, uScreenRect.x+aaU, vArcU.x)
                    * (1.-smoothstep(uScreenRect.y-aaU, uScreenRect.y+aaU, vArcU.x));
      float inDispY = smoothstep(uScreenRect.z-aaY, uScreenRect.z+aaY, y)
                    * (1.-smoothstep(uScreenRect.w-aaY, uScreenRect.w+aaY, y));
      float arcDisplay = onArc * inDispU * inDispY;
      float arcBezel = clamp(arcHousing - arcDisplay, 0., 1.);

      // Single bounded non-repeating Q'S EYE media composition (abstract, no photo/trademark).
      float su = clamp((vArcU.x - uScreenRect.x) / max(uScreenRect.y - uScreenRect.x, 1e-4), 0., 1.);
      float sv = clamp((y - uScreenRect.z) / max(uScreenRect.w - uScreenRect.z, 1e-4), 0., 1.);
      vec3 ledBg = mix(vec3(.04,.09,.15), vec3(.10,.24,.34), sv*.75 + su*.25);
      float diagRibbon = 1.-smoothstep(.11, .16, abs(sv - (.24 + .52*su)));
      float warmBlock = smoothstep(.62,.66,su)*(1.-smoothstep(.88,.92,su))*smoothstep(.22,.26,sv)*(1.-smoothstep(.76,.80,sv));
      float leftBar = smoothstep(.08,.11,su)*(1.-smoothstep(.34,.37,su))*smoothstep(.56,.60,sv)*(1.-smoothstep(.72,.76,sv));
      float subBar = smoothstep(.08,.11,su)*(1.-smoothstep(.48,.51,su))*smoothstep(.36,.39,sv)*(1.-smoothstep(.44,.47,sv));
      float scanline = .94 + .06 * sin(sv * 110.);
      vec3 arcLedColor = ledBg;
      arcLedColor = mix(arcLedColor, vec3(.22,.78,.82), diagRibbon * .85);
      arcLedColor = mix(arcLedColor, vec3(.95,.68,.28), warmBlock * .92);
      arcLedColor = mix(arcLedColor, vec3(.92,.96,.98), max(leftBar, subBar * .82));
      arcLedColor *= scanline;
      vec3 arcHousingColor = mix(vec3(.07,.09,.12), arcLedColor, arcDisplay);

      // Legacy fallback only when no bounded frontage screen spec is provided.
      float facesCrossing=smoothstep(.24,.62,dot(nF.xz,normalize(-vFacadePosition.xz+vec2(.001))));
      float legacyScreen=(1.-useArcScreen)*media*facesCrossing*smoothstep(5.6,5.8,y)*(1.-smoothstep(17.,17.2,y));
      vec2 advert=fract(vec2(horizontal/10.,y/6.));
      vec2 advertEdge=abs(advert-.5);
      vec2 anti=clamp(fwidth(advert),vec2(.004),vec2(.07));
      float graphic=1.-smoothstep(.20-anti.x,.20+anti.x,abs(advert.x-advert.y*.58-.21));
      float panel=(1.-smoothstep(.46-anti.x,.46+anti.x,advertEdge.x))
                 *(1.-smoothstep(.46-anti.y,.46+anti.y,advertEdge.y));
      vec3 legacyScreenColor=mix(vec3(.018,.032,.043),uFacAccent*(.45+.95*graphic),panel);

      float screen = max(legacyScreen, arcHousing);
      vec3 screenColor = mix(legacyScreenColor, arcHousingColor, useArcScreen);

      float windowMask=mix(pane*(1.-entry),groundPane,entry)* (1.-screen);
      float roofLip=1.-smoothstep(.12,.29,abs(y-(uFacHeight-.34)));
      float sill=1.-smoothstep(.014,.047+aa.y,abs(uv.y-.15));
      float recess=windowMask*(1.-smoothstep(.04,.32,edge.y));
      float trimMask=max(max(max(cornice,(1.-pane)*office*.35),roofLip*.78), arcBezel);
      vec3 painted=mix(base,glass*(1.-.19*recess),windowMask);
      painted=mix(painted,base*1.12,sill*(1.-entry)*(1.-office*.65)*(1.-screen)*.43);
      painted=mix(painted,screenColor,screen*mix(.93,1.0,useArcScreen));
      painted=mix(painted,uFacAccent*.66,trimMask*(1.-arcBezel)*(.42+street*.33));
      diffuseColor.rgb=painted;
    `).replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
      if(vEdgeRange.y>.005){
        float width=min(.56,vEdgeRange.y*.38);
        float w0=1.-smoothstep(.0,width,vEdgeRange.x);
        float w1=1.-smoothstep(.0,width,vEdgeRange.y-vEdgeRange.x);
        vec3 smoothN=normalize(nF*(1.-w0-w1)+vec3(vCornerTurns.x,0.,vCornerTurns.y)*w0
            +vec3(vCornerTurns.z,0.,vCornerTurns.w)*w1);
        float roofSoft=.24*smoothstep(uFacHeight-.52,uFacHeight-.025,y);
        vec3 facadeT = normalize(vec3(nF.z,0.,-nF.x));
        // Small directional returns at the window reveals. Stop at distance
        // before the sub-pixel jambs would flicker or compete with corners.
        float lodReturn=1.-smoothstep(.032,.16,max(aa.x,aa.y));
        float jamb=(1.-smoothstep(.015,.063,abs(edge.x-frame.x)))
            *smoothstep(frame.y-.01,frame.y+.085,edge.y)*sign(.5-uv.x);
        float head=(1.-smoothstep(.012,.047,abs(edge.y-frame.y)))
            *smoothstep(frame.x-.01,frame.x+.075,edge.x)*sign(.5-uv.y);
        float clear=(1.-screen)*(1.-entry)*lodReturn*(1.-max(w0,w1));
        vec3 detailedN=normalize(smoothN+clear*(.48*jamb*facadeT+vec3(0.,.44*head,0.)));
        vec3 roofN=normalize(mix(detailedN,vec3(0.,1.,0.),roofSoft));
        normal = normalize(mat3(viewMatrix) * roofN);
      }
    `).replace("#include <roughnessmap_fragment>", `#include <roughnessmap_fragment>
      roughnessFactor=mix(mix(roughnessFactor,uFacPBR.x,windowMask),uFacPBR.z,trimMask);
      roughnessFactor=mix(roughnessFactor,uScreenMeta.w,arcDisplay);
    `).replace("#include <metalnessmap_fragment>", `#include <metalnessmap_fragment>
      metalnessFactor=mix(mix(metalnessFactor,uFacPBR.y,windowMask),uFacPBR.w,trimMask);
      metalnessFactor=mix(metalnessFactor,uScreenMetal,arcDisplay);
    `).replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
      totalEmissiveRadiance += arcLedColor * arcDisplay * .42;
    `);
  };
  material.customProgramCacheKey=()=>"shibuya-facade-corner-light-v3";
  return material;
}
