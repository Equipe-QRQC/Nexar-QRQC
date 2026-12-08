/**
 * Bloco "Medidas protetivas": leituras de sensor da máquina e o que fazer
 * antes de quebrar. Usado no mapa da fábrica e na página 3D da máquina.
 *
 *   import { montarMedidas } from '/static/js/medidas_protetivas.js';
 *   montarMedidas(elemento, maquinaId);
 *
 * Os dados vêm de /api/maquinas/<id>/sensores. Enquanto o sensor físico não
 * existe a API responde com `simulado: true`, e o aviso de dado simulado é
 * desenhado SEMPRE que essa marca vier — não tire isso da tela: leitura
 * inventada que parece real é pior do que não ter tela nenhuma.
 */

const NIVEL = {
  critico: { txt: 'Crítico', cor: 'critico' },
  atencao: { txt: 'Atenção', cor: 'atencao' },
  ok: { txt: 'Normal', cor: 'ok' },
};

function el(tag, attrs = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v;
    else if (k === 'html') e.innerHTML = v;   // só com conteúdo estático
    else e.setAttribute(k, v);
  }
  filhos.forEach(f => f != null && e.append(f));
  return e;
}

/** Minigráfico da série dos últimos dias, em SVG — sem biblioteca. */
function faixa(serie, nivel) {
  const larg = 100, alt = 22;
  const min = Math.min(...serie), max = Math.max(...serie);
  const amp = (max - min) || 1;
  const pontos = serie.map((v, i) => {
    const x = (i / (serie.length - 1)) * larg;
    const y = alt - ((v - min) / amp) * (alt - 3) - 1.5;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', `0 0 ${larg} ${alt}`);
  svg.setAttribute('class', `mp-serie ${nivel}`);
  svg.setAttribute('aria-hidden', 'true');
  const linha = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
  linha.setAttribute('points', pontos);
  svg.append(linha);
  return svg;
}

function barraCanal(c) {
  // Posição da leitura entre o normal e o crítico, para a barra mostrar
  // "quanto falta" sem o operador precisar ler o número.
  const span = Math.abs(c.critico - c.alerta) || 1;
  const bruto = c.invertido ? (c.alerta - c.valor) / span : (c.valor - c.alerta) / span;
  const pct = Math.max(4, Math.min(100, (0.55 + bruto * 0.45) * 100));
  return el('div', { class: 'mp-barra' }, el('i', { style: `width:${pct}%`, class: c.nivel }));
}

function linhaCanal(c) {
  const limite = `${c.invertido ? 'mínimo' : 'limite'} ${c.alerta} ${c.unidade}`;
  const seta = { subindo: 'fa-arrow-trend-up', caindo: 'fa-arrow-trend-down', estavel: 'fa-minus' }[c.tendencia];
  return el('div', { class: `mp-canal ${c.nivel}` },
    el('div', { class: 'mp-canal-topo' },
      el('b', {}, c.nome),
      el('span', { class: 'mp-valor' }, `${c.valor} ${c.unidade}`)),
    el('div', { class: 'mp-canal-meio' },
      barraCanal(c),
      faixa(c.serie, c.nivel)),
    el('small', {},
      el('i', { class: `fas ${seta}`, 'aria-hidden': 'true' }),
      ` ${{ subindo: 'subindo', caindo: 'caindo', estavel: 'estável' }[c.tendencia]} desde ${c.desde}`,
      ` · ${limite}`,
      c.componente_nome ? ` · ${c.componente_nome}` : ''));
}

function linhaMedida(m) {
  return el('li', { class: `mp-medida ${m.nivel}` },
    el('div', { class: 'mp-medida-topo' },
      el('i', { class: `fas ${m.nivel === 'critico' ? 'fa-triangle-exclamation' : 'fa-screwdriver-wrench'}` }),
      el('b', {}, m.titulo)),
    el('small', {}, `Prazo sugerido: ${m.prazo}.`),
    el('small', { class: 'mp-medida-porque' }, `${m.leitura} — ${m.porque}.`));
}

// O mapa da fábrica redesenha o painel a cada atualização automática. Sem este
// cache o bloco piscaria "Lendo sensores…" de minuto em minuto.
const cache = new Map();
const VALIDADE = 5 * 60 * 1000;

export function montarMedidas(container, maquinaId) {
  const guardado = cache.get(maquinaId);
  if (guardado && Date.now() - guardado.em < VALIDADE) {
    desenhar(container, guardado.dados);
    return Promise.resolve(guardado.dados);
  }
  container.replaceChildren(el('small', { class: 'mp-carregando' }, 'Lendo sensores…'));
  return fetch(`/api/maquinas/${maquinaId}/sensores`)
    .then(r => (r.ok ? r.json() : Promise.reject(new Error(r.status))))
    .then(d => { cache.set(maquinaId, { em: Date.now(), dados: d }); desenhar(container, d); return d; })
    .catch(() => {
      container.replaceChildren(el('small', { class: 'mp-carregando' },
        'Não foi possível ler os sensores desta máquina agora.'));
    });
}

function desenhar(container, d) {
  const n = NIVEL[d.nivel] || NIVEL.ok;
  const caixa = el('div', { class: `mp-bloco ${n.cor}` });

  caixa.append(el('div', { class: 'mp-cab' },
    el('i', { class: 'fas fa-wave-square' }),
    el('b', {}, 'Medidas protetivas'),
    el('span', { class: `mp-sel ${n.cor}` }, n.txt)));

  if (d.simulado) {
    caixa.append(el('p', { class: 'mp-simulado' },
      el('i', { class: 'fas fa-flask' }),
      el('span', {}, d.aviso || 'Dados de sensor simulados para teste.')));
  }

  if (d.medidas?.length) {
    caixa.append(el('ul', { class: 'mp-medidas' }, ...d.medidas.map(linhaMedida)));
  } else {
    caixa.append(el('p', { class: 'mp-sem' },
      el('i', { class: 'fas fa-circle-check' }),
      el('span', {}, 'Nenhuma leitura fora da faixa. Siga o plano de manutenção normal.')));
  }

  const leituras = el('div', { class: 'mp-canais' }, ...(d.canais || []).map(linhaCanal));
  const detalhe = el('details', { class: 'mp-detalhe' },
    el('summary', {}, `Leituras dos sensores (${(d.canais || []).length})`), leituras);
  if (d.medidas?.length) detalhe.open = true;
  caixa.append(detalhe, el('small', { class: 'mp-rodape' }, `Atualizado em ${d.atualizado_em}.`));

  container.replaceChildren(caixa);
}
