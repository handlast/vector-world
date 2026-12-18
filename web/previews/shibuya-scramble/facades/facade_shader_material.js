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

  const sc = profile.streetCommercial || null;
  const hasSc = Boolean(sc);
  const scPodium = hasSc
    ? new THREE.Vector4(sc.podiumHeight, sc.podiumBay, sc.podiumPitch, sc.podiumGlassRatio)
    : new THREE.Vector4(profile.base, profile.bay, profile.pitch, 0.75);
  const scPodiumExt = hasSc
    ? new THREE.Vector4(sc.podiumGlassHeightRatio, sc.dividerHeight, sc.roofProfile?.parapetHeight ?? 1.0, 1.0)
    : new THREE.Vector4(0.75, 0.5, 0.6, 0.0);
  const scUpper = hasSc
    ? new THREE.Vector4(sc.upperBay, sc.upperPitch, sc.windowWidthRatio, sc.windowHeightRatio)
    : new THREE.Vector4(profile.bay, profile.pitch, 0.65, 0.55);
  const scPodiumPBR = hasSc
    ? new THREE.Vector4(roughness(sc.podiumWall), metalness(sc.podiumWall), roughness(sc.podiumGlass), metalness(sc.podiumGlass))
    : new THREE.Vector4(roughness(profile.wall), metalness(profile.wall), roughness(profile.glass), metalness(profile.glass));
  const scPodiumColor = new THREE.Color(hasSc ? sc.podiumColor : profile.color);
  const scPodiumGlassTint = new THREE.Color(hasSc ? sc.podiumGlassTint : 0x455560);
  const scDividerColor = new THREE.Color(hasSc ? sc.dividerColor : profile.accent);
  const scRoofCapColor = new THREE.Color(hasSc && sc.roofProfile ? sc.roofProfile.capColor : profile.color);

  const entry = hasSc ? sc.entryAnchor : null;
  const scEntry = entry
    ? new THREE.Vector4(entry.worldPos[0], entry.worldPos[1], entry.widthM * 0.5, entry.heightM)
    : new THREE.Vector4(0, 0, 0, 0);
  const scEntryNormal = entry
    ? new THREE.Vector4(entry.frontNormalXZ[0], entry.frontNormalXZ[1], entry.normalThreshold, 1.0)
    : new THREE.Vector4(0, 1, 1, 0.0);
  const scEntryColor = new THREE.Color(entry ? entry.color : 0x000000);
  const scEntryPBR = entry
    ? new THREE.Vector2(roughness(entry.materialId), metalness(entry.materialId))
    : new THREE.Vector2(roughness(profile.glass), metalness(profile.glass));

  const signage = hasSc ? sc.signageBand : null;
  const scSignage = signage
    ? new THREE.Vector4(signage.yRange[0], signage.yRange[1], signage.normalThreshold, 1.0)
    : new THREE.Vector4(0, 0, 1, 0.0);
  const scSignageNormal = signage
    ? new THREE.Vector2(signage.frontNormalXZ[0], signage.frontNormalXZ[1])
    : new THREE.Vector2(0, 1);
  const scSignageColor = new THREE.Color(signage ? signage.color : 0x000000);
  const scSignagePBR = signage
    ? new THREE.Vector2(roughness(signage.materialId), metalness(signage.materialId))
    : new THREE.Vector2(roughness(profile.trim), metalness(profile.trim));

  material.onBeforeCompile=shader=>{
    Object.assign(shader.uniforms,{
      uFacHeight:{value:height},
      uFacPattern:{value:new THREE.Vector4(profile.style,profile.bay,profile.pitch,profile.base)},
      uFacAccent:{value:new THREE.Color(profile.accent)},
      uFacPBR:{value:new THREE.Vector4(roughness(profile.glass),metalness(profile.glass),roughness(profile.trim),metalness(profile.trim))},
      uScreenRect:{value:screenRect},
      uScreenMeta:{value:new THREE.Vector4(hasArcScreen ? 1 : 0, bezelU, bezelY, screenRough)},
      uScreenMetal:{value:screenMetal},
      uScPodium:{value:scPodium},
      uScPodiumExt:{value:scPodiumExt},
      uScUpper:{value:scUpper},
      uScPodiumPBR:{value:scPodiumPBR},
      uScPodiumColor:{value:scPodiumColor},
      uScPodiumGlassTint:{value:scPodiumGlassTint},
      uScDividerColor:{value:scDividerColor},
      uScRoofCapColor:{value:scRoofCapColor},
      uScEntry:{value:scEntry},
      uScEntryNormal:{value:scEntryNormal},
      uScEntryColor:{value:scEntryColor},
      uScEntryPBR:{value:scEntryPBR},
      uScSignage:{value:scSignage},
      uScSignageNormal:{value:scSignageNormal},
      uScSignageColor:{value:scSignageColor},
      uScSignagePBR:{value:scSignagePBR},
    });
    shader.vertexShader=shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vFacadePosition; varying vec3 vFacadeNormal;\nvarying vec2 vEdgeRange; varying vec4 vCornerTurns; varying vec2 vArcU; attribute vec2 facadeEdgeRange; attribute vec4 facadeCornerTurns; attribute vec2 facadeArcU;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvFacadePosition = (modelMatrix * vec4(position,1.)).xyz; vFacadeNormal = mat3(modelMatrix) * normal; vEdgeRange = facadeEdgeRange; vCornerTurns = facadeCornerTurns; vArcU = facadeArcU;");
    shader.fragmentShader=shader.fragmentShader.replace("#include <common>", `#include <common>
      varying vec3 vFacadePosition; varying vec3 vFacadeNormal;
      varying vec2 vEdgeRange; varying vec4 vCornerTurns; varying vec2 vArcU;
      uniform float uFacHeight; uniform vec4 uFacPattern; uniform vec3 uFacAccent; uniform vec4 uFacPBR;
      uniform vec4 uScreenRect; uniform vec4 uScreenMeta; uniform float uScreenMetal;
      uniform vec4 uScPodium; uniform vec4 uScPodiumExt; uniform vec4 uScUpper; uniform vec4 uScPodiumPBR;
      uniform vec3 uScPodiumColor; uniform vec3 uScPodiumGlassTint; uniform vec3 uScDividerColor; uniform vec3 uScRoofCapColor;
      uniform vec4 uScEntry; uniform vec4 uScEntryNormal; uniform vec3 uScEntryColor; uniform vec2 uScEntryPBR;
      uniform vec4 uScSignage; uniform vec2 uScSignageNormal; uniform vec3 uScSignageColor; uniform vec2 uScSignagePBR;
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
      float useSc = street * step(.5, uScPodiumExt.w);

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

      // Single bounded non-repeating frontage media composition (abstract, no photo/trademark).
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

      // Generic reusable "retail podium + office window band" template (style = 2, uScPodiumExt.w > 0.5).
      float scPodiumMask = 0.;
      float scPodiumGlassMask = 0.;
      float scUpperGlassMask = 0.;
      float scDividerMask = 0.;
      float scEntryMask = 0.;
      float scSignMask = 0.;
      vec3 scEmissive = vec3(0.);
      if (useSc > 0.5) {
        float pH = uScPodium.x;
        float divHalf = uScPodiumExt.y * 0.5;
        float parapetH = uScPodiumExt.z;

        // Zone masks: lower retail podium, clear horizontal divider belt, upper office tower, roof parapet
        scDividerMask = 1. - smoothstep(divHalf - aaY, divHalf + aaY, abs(y - pH));
        scPodiumMask = (1. - smoothstep(pH - divHalf - aaY, pH - divHalf + aaY, y)) * (1. - scDividerMask);
        float scUpperZone = smoothstep(pH + divHalf - aaY, pH + divHalf + aaY, y);
        float scParapetMask = smoothstep(uFacHeight - parapetH - aaY, uFacHeight - parapetH + aaY, y);
        float scRoofCapLine = 1. - smoothstep(.10, .24 + aaY, abs(y - (uFacHeight - .22)));

        // Lower retail podium grid & wide glazed bays
        vec2 pGrid = vec2(horizontal / uScPodium.y, y / uScPodium.z);
        vec2 pUv = fract(pGrid), pEdge = min(pUv, 1. - pUv);
        vec2 pAa = clamp(fwidth(pGrid), vec2(.002), vec2(.20));
        vec2 pFrame = vec2((1. - uScPodium.w) * 0.5, (1. - uScPodiumExt.x) * 0.5);
        float pPane = smoothstep(pFrame.x - pAa.x, pFrame.x + pAa.x, pEdge.x)
                    * smoothstep(pFrame.y - pAa.y, pFrame.y + pAa.y, pEdge.y);
        float pKick = smoothstep(.24, .44, y);
        scPodiumGlassMask = scPodiumMask * pPane * pKick;
        float pSeed = facSeed(floor(pGrid) + vec2(3.1, 7.3));
        vec3 pWallCol = uScPodiumColor * (.93 + .12 * pSeed);
        // Subtle sunlit interior shelf/depth gradient inside retail glass bays
        float pShelf = .84 + .26 * smoothstep(.15, .82, pUv.y) + .08 * sin(pUv.x * 6.2831);
        vec3 pGlassCol = mix(uScPodiumGlassTint * .55, uScPodiumGlassTint * 1.45, pSeed * .45 + .45) * pShelf;
        vec3 scPainted = mix(pWallCol, pGlassCol, scPodiumGlassMask);
        scEmissive += pGlassCol * scPodiumGlassMask * .14;

        // Upper office window band grid (starts cleanly above podiumHeight + divider)
        float upperY = max(y - (pH + divHalf), 0.0);
        vec2 uGrid = vec2(horizontal / uScUpper.x, upperY / uScUpper.y);
        vec2 uUv = fract(uGrid), uEdge = min(uUv, 1. - uUv);
        vec2 uAa = clamp(fwidth(uGrid), vec2(.002), vec2(.22));
        vec2 uFrame = vec2((1. - uScUpper.z) * 0.5, (1. - uScUpper.w) * 0.5);
        float uPane = smoothstep(uFrame.x - uAa.x, uFrame.x + uAa.x, uEdge.x)
                    * smoothstep(uFrame.y - uAa.y, uFrame.y + uAa.y, uEdge.y);
        scUpperGlassMask = scUpperZone * (1. - scParapetMask) * uPane;
        float uSeed = facSeed(floor(uGrid) + vec2(11.7, 5.9));
        vec3 uWallCol = diffuseColor.rgb * (.92 + .12 * uSeed);
        vec3 uGlassCol = mix(vec3(.045, .078, .105), vec3(.22, .33, .41), uSeed * .68 + .15);
        float uBlind = smoothstep(.58, .64, uUv.y) * step(.62, uSeed) * scUpperGlassMask;
        uGlassCol = mix(uGlassCol, vec3(.44, .52, .56), uBlind * .55);
        float uSill = (1. - smoothstep(.016, .048 + uAa.y, abs(uUv.y - uFrame.y))) * scUpperZone * (1. - scParapetMask);
        float uRecess = scUpperGlassMask * (1. - smoothstep(.03, .26, uEdge.y));
        vec3 uPainted = mix(uWallCol, uGlassCol * (1. - .18 * uRecess), scUpperGlassMask);
        uPainted = mix(uPainted, uWallCol * 1.13, uSill * .50);

        // Combine podium and upper office tower
        scPainted = mix(scPainted, uPainted, scUpperZone);

        // Clear horizontal podium-to-office divider cornice with top highlight & bottom shadow
        float divRel = clamp((y - (pH - divHalf)) / max(uScPodiumExt.y, 1e-3), 0., 1.);
        vec3 divShade = uScDividerColor * mix(.72, 1.18, smoothstep(.18, .85, divRel));
        scPainted = mix(scPainted, divShade, scDividerMask);

        // Optional instance-level street-facing signage fascia band
        if (uScSignage.w > 0.5) {
          float signFace = smoothstep(uScSignage.z - .08, uScSignage.z + .08, dot(nF.xz, uScSignageNormal));
          float inSignY = smoothstep(uScSignage.x - aaY, uScSignage.x + aaY, y)
                        * (1. - smoothstep(uScSignage.y - aaY, uScSignage.y + aaY, y));
          scSignMask = signFace * inSignY * (1. - scDividerMask);
          float signBorder = 1. - smoothstep(.05, .14, min(y - uScSignage.x, uScSignage.y - y));
          vec3 signCol = mix(uScSignageColor, uScSignageColor * .55, signBorder * .75);
          scPainted = mix(scPainted, signCol, scSignMask);
          scEmissive += uScSignageColor * scSignMask * (1. - signBorder) * .16;
        }

        // Optional instance-level ground-floor entrance anchor portal
        if (uScEntryNormal.w > 0.5) {
          float entryFace = smoothstep(uScEntryNormal.z - .08, uScEntryNormal.z + .08, dot(nF.xz, uScEntryNormal.xy));
          float entryDist = length(vFacadePosition.xz - uScEntry.xy);
          float inEntryW = 1. - smoothstep(uScEntry.z - .18, uScEntry.z + .18, entryDist);
          float inEntryH = 1. - smoothstep(uScEntry.w - .14, uScEntry.w + .14, y);
          float entryPortal = entryFace * inEntryW * inEntryH * (1. - scSignMask);
          float entryLintel = entryFace * inEntryW * (1. - smoothstep(.10, .26, abs(y - uScEntry.w)));
          float entrySideFrame = entryFace * (1. - smoothstep(.14, .30, abs(entryDist - uScEntry.z))) * inEntryH;
          float doorMullion = 1. - smoothstep(.04, .09, abs(fract(entryDist * .52) - .5));
          float transomBar = 1. - smoothstep(.06, .12, abs(y - uScEntry.w * .72));
          float glassInterior = smoothstep(.14, .28, y) * (1. - max(doorMullion * .85, transomBar * .9));
          vec3 warmGlass = mix(uScPodiumGlassTint * .65, uScEntryColor * .92, .42 + .35 * smoothstep(.2, uScEntry.w, y));
          vec3 portalFill = mix(uScDividerColor * .65, warmGlass, glassInterior);
          scEntryMask = max(max(entryPortal, entryLintel), entrySideFrame);
          vec3 entryCol = mix(portalFill, uScEntryColor * 1.08, max(entryLintel * .9, entrySideFrame * .75));
          scPainted = mix(scPainted, entryCol, scEntryMask);
          scEmissive += uScEntryColor * entryPortal * glassInterior * .24;
        }

        // Instance-level roof parapet profile
        scPainted = mix(scPainted, uScRoofCapColor, scParapetMask * .88);
        scPainted = mix(scPainted, uScDividerColor * 1.08, scRoofCapLine * .65);

        painted = scPainted;
        // Feed template masks & grid into downstream normal/roughness/metalness blocks
        windowMask = max(scUpperGlassMask, scPodiumGlassMask);
        trimMask = max(scDividerMask, scRoofCapLine * .75);
        grid = mix(uGrid, pGrid, scPodiumMask);
        uv = mix(uUv, pUv, scPodiumMask);
        edge = mix(uEdge, pEdge, scPodiumMask);
        aa = mix(uAa, pAa, scPodiumMask);
        frame = mix(uFrame, pFrame, scPodiumMask);
        entry = max(scEntryMask, scSignMask);
      }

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
      if (useSc > 0.5) {
        roughnessFactor = mix(roughnessFactor, uScPodiumPBR.x, scPodiumMask * (1. - scPodiumGlassMask));
        roughnessFactor = mix(roughnessFactor, uScPodiumPBR.z, scPodiumGlassMask);
        roughnessFactor = mix(roughnessFactor, uScSignagePBR.x, scSignMask);
        roughnessFactor = mix(roughnessFactor, uScEntryPBR.x, scEntryMask);
      }
      roughnessFactor=mix(roughnessFactor,uScreenMeta.w,arcDisplay);
    `).replace("#include <metalnessmap_fragment>", `#include <metalnessmap_fragment>
      metalnessFactor=mix(mix(metalnessFactor,uFacPBR.y,windowMask),uFacPBR.w,trimMask);
      if (useSc > 0.5) {
        metalnessFactor = mix(metalnessFactor, uScPodiumPBR.y, scPodiumMask * (1. - scPodiumGlassMask));
        metalnessFactor = mix(metalnessFactor, uScPodiumPBR.w, scPodiumGlassMask);
        metalnessFactor = mix(metalnessFactor, uScSignagePBR.y, scSignMask);
        metalnessFactor = mix(metalnessFactor, uScEntryPBR.y, scEntryMask);
      }
      metalnessFactor=mix(metalnessFactor,uScreenMetal,arcDisplay);
    `).replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
      totalEmissiveRadiance += arcLedColor * arcDisplay * .42 + scEmissive;
    `);
  };
  material.customProgramCacheKey=()=>"shibuya-facade-corner-light-v4";
  return material;
}
