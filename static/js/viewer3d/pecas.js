/**
 * Peças de um modelo CAD: agrupamento e os dois efeitos que dependem dele.
 *
 * O Viewer3D monta esse mapa ao carregar uma máquina sozinha. A vista 3D da
 * fábrica desenha várias máquinas em cena própria, sem Viewer3D, e precisava
 * do mesmo agrupamento para oferecer Raio-X e desmontagem na máquina
 * selecionada. Em vez de repetir o código, as duas telas usam estas funções.
 *
 * Os dados vêm do próprio GLB (userData gravado na importação do CAD):
 * componentId, explode, casca e interno.
 */
import * as THREE from 'three';

/** Guarda o material original do mesh, para o Raio-X conseguir desfazer depois. */
function guardarMaterial(m) {
  if (m.userData._mat) return;
  // Só o que o Raio-X mexe. A cor de status (emissive) é do mapa da fábrica e
  // continua valendo com o Raio-X ligado, por isso não entra aqui.
  m.userData._mat = { opacity: m.material.opacity, transparent: m.material.transparent };
}

/**
 * Agrupa os nós de `raiz` por componentId.
 * @returns {Map<string, {obj, basePos, explode, casca, interno, meshes}>}
 */
export function mapearPecas(raiz) {
  const pecas = new Map();
  raiz.traverse(o => {
    if (o.isMesh) guardarMaterial(o);
    const id = o.userData.componentId;
    if (!id || pecas.has(id)) return;
    const meshes = [];
    o.traverse(m => { if (m.isMesh) meshes.push(m); });
    pecas.set(id, {
      obj: o,
      basePos: o.position.clone(),
      explode: new THREE.Vector3(...(o.userData.explode || [0, 0, 0])),
      casca: !!o.userData.casca,
      interno: !!o.userData.interno,
      meshes,
    });
  });
  return pecas;
}

/**
 * Deixa a máquina translúcida para revelar as peças internas. A carcaça some
 * quase por completo; o resto fica a 20%. Peças em foco continuam sólidas.
 *
 * @param {Function} emFoco  recebe o id da peça e devolve true para mantê-la sólida
 */
export function aplicarRaioX(pecas, ativo, emFoco = () => false) {
  for (const [id, c] of pecas) {
    const solida = !ativo || emFoco(id);
    const opacidade = solida ? null : (c.casca ? 0.08 : 0.2);
    const transp = opacidade !== null;
    c.meshes.forEach(m => {
      const o = m.userData._mat;
      if (!o) return;
      const transparent = transp || o.transparent;
      if (m.material.transparent !== transparent) {
        m.material.transparent = transparent;
        m.material.needsUpdate = true;
      }
      m.material.opacity = transp ? opacidade : o.opacity;
      m.material.depthWrite = !transp;
      m.castShadow = !transp;
    });
  }
}

/**
 * Afasta cada peça na direção gravada no CAD. `t` vai de 0 (montada) a 1.
 *
 * O deslocamento é dividido pela escala do pai porque o mapa da fábrica
 * reduz as máquinas para caber na planta — sem isso, as peças se afastariam
 * muito mais do que o tamanho da máquina ali.
 */
export function aplicarExplosao(pecas, t) {
  for (const c of pecas.values()) {
    c.obj.position.copy(c.basePos).addScaledVector(c.explode, t / (c.obj.parent?.scale.x || 1));
  }
}
