<script setup lang="ts">
import { onMounted, ref } from "vue";
import { withBase } from "vitepress";

const props = defineProps<{ lang?: "pt" | "en" }>();
const en = props.lang === "en";

const INSTALL = "claude plugin install flow --marketplace eusilvio/claude-workflow";

const t = en
  ? {
      title: "Every stage runs in an agent that does not trust the one before it.",
      lede: "A reliability layer for code that agents write. One sentence becomes an issue with verifiable criteria, a pull request and a QA report with evidence. Nothing is approved without proof, and merging stays with you.",
      install: "Install",
      how: "How it works",
      installLink: "/en/guide/overview#install",
      howLink: "/en/guide/overview",
      copy: "Copy",
      copied: "Copied",
      stations: ["Spec", "Implement", "QA", "You"],
      loop: "FAIL goes back",
      lineTitle: "What each stop hands over",
      guardsTitle: "What no agent can do",
      guards: [
        ["Merge a pull request", "/flow:merge runs only when you type it. /flow:run --merge needs consent a hook records from your own prompt."],
        ["Push to the default branch", "Blocked inside every subagent, whatever the command looks like: /usr/bin/gh, env gh and bash -c included."],
        ["Grade its own work", "Only flow:qa may post a QA report. The implementer is denied, even through a body file."],
        ["Skip the evidence", "Each stage ends with a verdict line. Without it the hook sends the agent back to work."],
      ],
      measuredTitle: "Measured with and without the plugin",
      measured: [
        ["/flow:init --check", "1.00", "0.33"],
        ["/flow:issue --local", "1.00", "0.00"],
        ["/flow:learn", "1.00", "0.00"],
      ],
      withLabel: "with flow",
      withoutLabel: "without",
      measuredNote: "Without the plugin the session fixed the bug straight away instead of specifying it, and left the business rule only in its reply.",
      measuredLink: "/guide/medicao",
      measuredMore: "How it was measured (pt-BR)",
      endTitle: "Two commands, then /flow:init in your repo",
    }
  : {
      title: "Cada etapa roda num agente que não confia na anterior.",
      lede: "Uma camada de confiabilidade para o código que agentes escrevem. Uma frase vira issue com critérios verificáveis, pull request e relatório de QA com evidência. Nada é aprovado sem prova, e o merge é seu.",
      install: "Instalar",
      how: "Como funciona",
      installLink: "/guide/instalacao",
      howLink: "/guide/como-funciona",
      copy: "Copiar",
      copied: "Copiado",
      stations: ["Spec", "Implementação", "QA", "Você"],
      loop: "FAIL volta",
      lineTitle: "O que cada estação entrega",
      guardsTitle: "O que nenhum agente consegue fazer",
      guards: [
        ["Fazer merge de pull request", "O /flow:merge só roda quando você digita. O /flow:run --merge exige uma autorização que um hook grava a partir do seu próprio prompt."],
        ["Dar push na branch principal", "Bloqueado dentro de qualquer subagente, seja qual for a forma do comando: /usr/bin/gh, env gh e bash -c incluídos."],
        ["Avaliar o próprio trabalho", "Só o flow:qa posta QA report. O implementer é barrado, até quando tenta pelo arquivo do corpo do comentário."],
        ["Terminar sem evidência", "Cada etapa termina com uma linha de veredito. Sem ela, o hook devolve o agente ao trabalho."],
      ],
      measuredTitle: "Medido com e sem o plugin",
      measured: [
        ["/flow:init --check", "1,00", "0,33"],
        ["/flow:issue --local", "1,00", "0,00"],
        ["/flow:learn", "1,00", "0,00"],
      ],
      withLabel: "com o flow",
      withoutLabel: "sem",
      measuredNote: "Sem o plugin, a sessão corrigiu o bug direto em vez de especificá-lo e deixou a regra de negócio só na resposta.",
      measuredLink: "/guide/medicao",
      measuredMore: "Como foi medido",
      endTitle: "Dois comandos, depois /flow:init no seu repo",
    };

const copied = ref(false);
async function copy() {
  try {
    await navigator.clipboard.writeText(INSTALL);
    copied.value = true;
    setTimeout(() => (copied.value = false), 1800);
  } catch {
    copied.value = false;
  }
}

const map = ref<SVGSVGElement | null>(null);
onMounted(() => {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches && map.value) {
    map.value.pauseAnimations();
    map.value.setCurrentTime(6);
  }
});
</script>

<template>
  <div class="fh" :lang="en ? 'en' : 'pt-BR'">
    <!-- Abertura: a frase e a instalação, sem enfeite -->
    <section class="fh-hero">
      <div class="fh-hero-text">
      <h1 class="fh-title">{{ t.title }}</h1>
      <p class="fh-lede">{{ t.lede }}</p>
      <div class="fh-install-line">
        <code>{{ INSTALL }}</code>
        <button type="button" class="fh-copy" @click="copy">{{ copied ? t.copied : t.copy }}</button>
      </div>
      <div class="fh-actions">
        <a class="fh-btn fh-btn--go" :href="withBase(t.installLink)">{{ t.install }}</a>
        <a class="fh-btn" :href="withBase(t.howLink)">{{ t.how }}</a>
      </div>
      </div>
      <figure class="fh-demo">
        <img :src="withBase('/demo.svg')" :alt="en ? 'Terminal: /flow:issue opens issue #231, the implementer opens PR #232, QA fails C4, the fix lands in the same PR, QA passes 6/6 and hands back /flow:merge 232' : 'Terminal: /flow:issue abre a issue #231, o implementer abre o PR #232, o QA reprova o C4, a correção entra no mesmo PR, o QA aprova 6/6 e devolve /flow:merge 232'" width="960" height="499" />
      </figure>
    </section>

    <!-- A linha: cada estação desce até o que ela entrega -->
    <section class="fh-line" :aria-label="t.lineTitle">
      <h2 class="fh-h2">{{ t.lineTitle }}</h2>

      <svg ref="map" class="fh-map" viewBox="0 0 1000 150" role="img" :aria-label="t.stations.join(', ')">
        <defs>
          <linearGradient id="flowTrack" gradientUnits="userSpaceOnUse" x1="125" y1="0" x2="625" y2="0">
            <stop offset="0" stop-color="#ff8a4c" />
            <stop offset="0.55" stop-color="#e8613a" />
            <stop offset="1" stop-color="#c2410c" />
          </linearGradient>
        </defs>
        <path d="M625 100 H875" class="ln-wait" />
        <path d="M125 100 H625" class="ln" />
        <path d="M625 100 C625 20 375 20 375 100" class="ln-loop" />
        <text x="500" y="30" class="loop-label" text-anchor="middle">{{ t.loop }}</text>
        <circle cx="125" cy="100" r="13" class="st" />
        <circle cx="375" cy="100" r="13" class="st" />
        <circle cx="625" cy="100" r="13" class="st" />
        <circle cx="875" cy="100" r="22" class="st-you" />
        <circle cx="875" cy="100" r="8" class="st-you-core" />
        <circle r="7" class="train" opacity="0">
          <set attributeName="opacity" to="1" begin="0.3s" fill="freeze" />
          <animateMotion dur="5s" begin="0.3s" fill="freeze" calcMode="linear"
            keyPoints="0;0.27;0.47;0.66;0.85;1" keyTimes="0;0.25;0.45;0.62;0.8;1"
            path="M125 100 H375 H625 C625 20 375 20 375 100 H625 H875" />
        </circle>
      </svg>

      <ol class="fh-stops">
        <!-- 1. Spec: a issue -->
        <li class="stop">
          <h3 class="stop-name">{{ t.stations[0] }}</h3>
          <article class="doc">
            <header class="doc-head"><span class="doc-kind">Issue #231</span><span class="doc-state">{{ en ? "open" : "aberta" }}</span></header>
            <p class="doc-title">{{ en ? "Quote ignores the branch-client discount" : "Orçamento não aplica desconto quando o cliente é filial" }}</p>
            <p class="doc-label">{{ en ? "Map" : "Mapa" }}</p>
            <p class="doc-mono">quotes/service.ts:142<br />shared/quotes.ts:21</p>
            <p class="doc-label">{{ en ? "Success criteria" : "Critérios de sucesso" }}</p>
            <ul class="doc-checks">
              <li><span class="box"></span>C1 {{ en ? "branch client gets 10% off" : "cliente filial recebe 10%" }}<code>verify: POST /v1/quotes</code></li>
              <li><span class="box"></span>C4 {{ en ? "empty item list answers 400" : "lista de itens vazia responde 400" }}<code>verify: itens: []</code></li>
            </ul>
            <p class="doc-foot">{{ en ? "Open decisions: none" : "Decisões em aberto: nenhuma" }}</p>
          </article>
        </li>

        <!-- 2. Implementação: o PR -->
        <li class="stop">
          <h3 class="stop-name">{{ t.stations[1] }}</h3>
          <article class="doc">
            <header class="doc-head"><span class="doc-kind">PR #232</span><span class="doc-state">Closes #231</span></header>
            <p class="doc-title">fix(quotes): {{ en ? "apply branch discount" : "desconto de filial" }}</p>
            <p class="doc-mono">../loja-wt/231</p>
            <table class="doc-diff">
              <tbody>
                <tr><td>quotes/service.ts</td><td class="add">+31</td><td class="del">−6</td></tr>
                <tr><td>quotes.test.ts</td><td class="add">+7</td><td class="del">−0</td></tr>
              </tbody>
            </table>
            <p class="doc-label">{{ en ? "Checks scoped to the diff" : "Checks escopados ao diff" }}</p>
            <p class="doc-mono">{{ en ? "2 files, 41 tests, green" : "2 arquivos, 41 testes, verdes" }}</p>
            <p class="doc-foot">{{ en ? "Never graded by who wrote it" : "Nunca avaliado por quem escreveu" }}</p>
          </article>
        </li>

        <!-- 3. QA: o relatório -->
        <li class="stop">
          <h3 class="stop-name">{{ t.stations[2] }}</h3>
          <article class="doc">
            <header class="doc-head"><span class="doc-kind">QA report</span><span class="doc-state">round 2 @ a3f9c1e</span></header>
            <table class="doc-qa">
              <tbody>
                <tr><td>C1</td><td class="pass">PASS</td><td>POST → 900</td></tr>
                <tr><td>C2</td><td class="pass">PASS</td><td>GET → 200</td></tr>
                <tr><td>C3</td><td class="pass">PASS</td><td>{{ en ? "row saved" : "linha gravada" }}</td></tr>
                <tr><td>C4</td><td class="pass">PASS</td><td>[] → 400</td></tr>
              </tbody>
            </table>
            <p class="doc-label">Round 1</p>
            <p class="doc-mono"><span class="fail">C4 FAIL</span> [] → 500<br />{{ en ? "fixed in the same PR" : "corrigido no mesmo PR" }}</p>
            <p class="doc-verdict">**Verdict: PASS**</p>
          </article>
        </li>

        <!-- 4. Você: o merge -->
        <li class="stop stop--you">
          <h3 class="stop-name">{{ t.stations[3] }}</h3>
          <article class="doc doc--you">
            <header class="doc-head"><span class="doc-kind">/flow:approve 232</span></header>
            <ul class="doc-gates">
              <li>{{ en ? "CI green" : "CI verde" }}</li>
              <li>{{ en ? "QA PASS on the PR head" : "QA PASS no head do PR" }}</li>
              <li>{{ en ? "no UNVERIFIED row" : "nenhuma linha UNVERIFIED" }}</li>
              <li>{{ en ? "your diff review" : "sua revisão do diff" }}</li>
            </ul>
            <p class="doc-wait">{{ en ? "Waiting for you." : "Esperando você." }}</p>
            <p class="doc-foot">{{ en ? "The only irreversible step, and the only one no agent can take." : "O único passo irreversível, e o único que nenhum agente executa." }}</p>
          </article>
        </li>
      </ol>
    </section>

    <!-- Guardrails: texto, sem cards -->
    <section class="fh-guards">
      <h2 class="fh-h2">{{ t.guardsTitle }}</h2>
      <dl>
        <div v-for="g in t.guards" :key="g[0]" class="guard">
          <dt>{{ g[0] }}</dt>
          <dd>{{ g[1] }}</dd>
        </div>
      </dl>
    </section>

    <!-- Medição -->
    <section class="fh-measured">
      <h2 class="fh-h2">{{ t.measuredTitle }}</h2>
      <div class="measured-grid">
        <table>
          <thead>
            <tr><th></th><th>{{ t.withLabel }}</th><th>{{ t.withoutLabel }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="row in t.measured" :key="row[0]">
              <td><code>{{ row[0] }}</code></td>
              <td class="score score--with">{{ row[1] }}</td>
              <td class="score">{{ row[2] }}</td>
            </tr>
          </tbody>
        </table>
        <div>
          <p class="measured-note">{{ t.measuredNote }}</p>
          <a class="fh-more" :href="withBase(t.measuredLink)">{{ t.measuredMore }}</a>
        </div>
      </div>
    </section>

    <!-- Fecho -->
    <section class="fh-end">
      <h2 class="fh-h2">{{ t.endTitle }}</h2>
      <pre><code>claude plugin marketplace add eusilvio/claude-workflow
claude plugin install flow@claude-workflow</code></pre>
    </section>
  </div>
</template>

<style scoped>
.fh {
  --ink: var(--vp-c-text-1);
  --muted: var(--flow-muted);
  --rule: var(--flow-border);
  --accent: var(--flow-orange);
  --accent-hi: var(--flow-orange-hi);
  --pass: var(--flow-pass);
  --fail: var(--flow-fail);
  --path: var(--flow-path);
  max-width: 1160px;
  margin: 0 auto;
  padding: 64px 24px 112px;
  color: var(--ink);
}

/* Abertura: texto à esquerda, o terminal do README à direita */
.fh-hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr);
  gap: 48px;
  align-items: center;
}

.fh-hero > * { min-width: 0; }

.fh-demo {
  margin: 0;
}

.fh-demo img {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 12px;
  border: 1px solid var(--rule);
  box-shadow: 0 30px 80px -30px rgba(232, 97, 58, 0.35);
}

.fh-title {
  font-weight: 800;
  color: var(--flow-text);
  font-size: clamp(2.2rem, 4vw, 3.4rem);
  line-height: 1.04;
  letter-spacing: -0.025em;
  max-width: 18ch;
  margin: 0;
}

.fh-lede {
  margin: 20px 0 0;
  max-width: 58ch;
  font-size: 1.18rem;
  line-height: 1.55;
  color: var(--muted);
}

.fh-install-line {
  display: flex;
  align-items: stretch;
  max-width: 680px;
  margin-top: 28px;
  border: 1px solid var(--flow-border-strong);
  border-radius: 10px;
  overflow: hidden;
  background: var(--flow-bg-alt);
}

.fh-install-line code {
  flex: 1;
  min-width: 0;
  padding: 12px 16px;
  font-family: var(--vp-font-family-mono);
  font-size: 0.92rem;
  overflow-x: auto;
  white-space: nowrap;
  background: none;
  color: var(--ink);
}

.fh-install-line code::before { content: "$ "; color: var(--muted); }

.fh-copy {
  padding: 0 18px;
  border-left: 1px solid var(--flow-border-strong);
  font-weight: 700;
  font-size: 0.9rem;
  color: var(--ink);
  background: var(--vp-c-bg-alt);
  cursor: pointer;
}

.fh-copy:hover { background: var(--vp-c-bg-soft); }

.fh-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 20px;
}

.fh-btn {
  display: inline-block;
  padding: 11px 22px;
  border: 1.5px solid var(--flow-border-strong);
  border-radius: 999px;
  font-weight: 700;
  color: var(--ink);
  text-decoration: none;
  transition: background-color 0.15s, color 0.15s;
}

.fh-btn:hover { background: var(--ink); color: var(--vp-c-bg); }

.fh-btn--go {
  background: linear-gradient(120deg, #ff8a4c, #e8613a 55%, #c2410c);
  border-color: transparent;
  color: #fff;
}

.fh-btn--go:hover { background: var(--accent-lo, #c2410c); color: #fff; }

.fh-btn:focus-visible, .fh-copy:focus-visible, .fh-more:focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 3px;
}

.fh-h2 {
  font-size: 1.55rem;
  font-weight: 800;
  letter-spacing: -0.015em;
  margin: 0;
  border: 0;
  padding: 0;
}

/* A linha */
.fh-line { margin-top: 96px; }

.fh-map {
  display: block;
  width: 100%;
  margin-top: 8px;
}

.ln {
  fill: none;
  stroke: url(#flowTrack);
  stroke-width: 7;
  stroke-linecap: round;
}

.ln-wait {
  fill: none;
  stroke: var(--flow-border-strong);
  stroke-width: 7;
  stroke-linecap: round;
}

.ln-loop {
  fill: none;
  stroke: var(--fail);
  stroke-width: 2.5;
  stroke-dasharray: 3 9;
  stroke-linecap: round;
}

.loop-label {
  font: 600 15px var(--vp-font-family-mono);
  fill: var(--fail);
}

.st {
  fill: var(--vp-c-bg);
  stroke: var(--accent);
  stroke-width: 6;
}

.st-you {
  fill: var(--vp-c-bg);
  stroke: var(--accent-hi);
  stroke-width: 7;
}

.st-you-core { fill: var(--accent-hi); }

.train {
  fill: var(--ink);
  stroke: var(--vp-c-bg);
  stroke-width: 3;
}

.fh-stops {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 28px;
}

/* Cada estação desce até o documento que entrega */
.stop {
  position: relative;
  padding-top: 8px;
}

.stop-name {
  font-size: 1.15rem;
  font-weight: 800;
  margin: 0 0 12px;
  text-align: center;
}

.stop--you .stop-name { color: var(--accent-hi); }

.doc {
  border: 1px solid var(--rule);
  border-top: 3px solid var(--accent);
  border-radius: 10px;
  background: var(--flow-panel);
  padding: 14px 16px 16px;
  font-size: 0.9rem;
  line-height: 1.45;
  min-height: 100%;
}

.doc--you { border-top-color: var(--accent-hi); }

.doc-mono, .doc-head .doc-kind { color: var(--flow-text-2); }
.doc-head .doc-kind { color: var(--accent-hi); }

.doc-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--rule);
  font-family: var(--vp-font-family-mono);
  font-size: 0.8rem;
}

.doc-kind { font-weight: 600; }
.doc-state { color: var(--muted); }

.doc-title {
  margin: 12px 0 0;
  font-weight: 700;
  font-size: 0.98rem;
  line-height: 1.35;
}

.doc-label {
  margin: 14px 0 4px;
  font-weight: 700;
  font-size: 0.8rem;
  color: var(--muted);
}

.doc-mono {
  margin: 8px 0 0;
  font-family: var(--vp-font-family-mono);
  font-size: 0.8rem;
  line-height: 1.6;
}

.doc-checks, .doc-gates {
  list-style: none;
  margin: 0;
  padding: 0;
}

.doc-checks li {
  display: grid;
  grid-template-columns: 14px 1fr;
  column-gap: 8px;
  margin: 6px 0;
}

.doc-checks .box {
  width: 12px;
  height: 12px;
  margin-top: 4px;
  border: 1.5px solid var(--ink);
}

.doc-checks code {
  grid-column: 2;
  font-size: 0.75rem;
  color: var(--muted);
  background: none;
  padding: 0;
}

.doc-diff, .doc-qa {
  width: 100%;
  margin-top: 10px;
  border-collapse: collapse;
  font-family: var(--vp-font-family-mono);
  font-size: 0.78rem;
  display: table;
}

.doc-diff td, .doc-qa td {
  padding: 5px 0;
  border-bottom: 1px solid var(--rule);
}

.doc-diff td:not(:first-child), .doc-qa td:nth-child(2) {
  text-align: right;
  padding-left: 8px;
  white-space: nowrap;
}

.doc-qa td:nth-child(3) {
  text-align: right;
  color: var(--muted);
  padding-left: 8px;
}

.add { color: var(--pass); }
.del { color: var(--fail); }
.pass { color: var(--pass); font-weight: 600; }
.fail { color: var(--fail); font-weight: 600; }

.doc-verdict {
  margin: 12px 0 0;
  font-family: var(--vp-font-family-mono);
  font-weight: 600;
  font-size: 0.82rem;
}

.doc-gates li {
  position: relative;
  padding: 7px 0 7px 22px;
  border-bottom: 1px solid var(--rule);
}

.doc-gates li::before {
  content: "";
  position: absolute;
  left: 2px;
  top: 12px;
  width: 9px;
  height: 5px;
  border-left: 2px solid var(--pass);
  border-bottom: 2px solid var(--pass);
  transform: rotate(-45deg);
}

.doc-wait {
  margin: 14px 0 0;
  font-weight: 800;
  font-size: 1.15rem;
  color: var(--accent-hi);
}

.doc-foot {
  margin: 12px 0 0;
  font-size: 0.8rem;
  color: var(--muted);
}

/* Guardrails */
.fh-guards { margin-top: 104px; }

.fh-guards dl {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 48px;
  margin: 20px 0 0;
}

.guard {
  padding: 18px 0;
  border-top: 1px solid var(--rule);
}

.guard dt {
  font-weight: 800;
  font-size: 1.08rem;
}

.guard dd {
  margin: 6px 0 0;
  color: var(--muted);
  line-height: 1.5;
  max-width: 52ch;
}

/* Medição */
.fh-measured { margin-top: 96px; }

.measured-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr);
  gap: 48px;
  align-items: start;
  margin-top: 20px;
}

.measured-grid table {
  width: 100%;
  border-collapse: collapse;
  display: table;
}

.measured-grid th {
  text-align: left;
  font-weight: 700;
  font-size: 0.9rem;
  padding: 8px 0;
  border-bottom: 1.5px solid var(--flow-border-strong);
}

.measured-grid td {
  padding: 11px 0;
  border-bottom: 1px solid var(--rule);
}

.score {
  font-weight: 800;
  font-size: 1.3rem;
  font-variant-numeric: tabular-nums;
  color: var(--muted);
}

.score--with { color: var(--pass); }

.measured-note {
  margin: 8px 0 0;
  font-size: 1.05rem;
  line-height: 1.55;
}

.fh-more {
  display: inline-block;
  margin-top: 14px;
  font-weight: 700;
  color: var(--ink);
  text-decoration: underline;
  text-decoration-thickness: 2px;
  text-decoration-color: var(--accent);
  text-underline-offset: 4px;
}

/* Fecho */
.fh-end {
  margin-top: 96px;
  padding-top: 40px;
  border-top: 1px solid var(--rule);
}

.fh-end pre {
  margin: 16px 0 0;
  padding: 18px 20px;
  border-radius: 10px;
  background: var(--flow-bg-alt);
  border: 1px solid var(--rule);
  overflow-x: auto;
  font-family: var(--vp-font-family-mono);
  font-size: 0.92rem;
  line-height: 1.8;
}

@media (max-width: 960px) {
  .fh-hero { grid-template-columns: minmax(0, 1fr); gap: 36px; }
  .fh-stops { margin-top: 20px; }
  .doc { min-height: 0; }
  .fh-stops { grid-template-columns: repeat(2, minmax(0, 1fr)); row-gap: 36px; }
  .fh-map { display: none; }
  .stop-name { text-align: left; }
}

@media (max-width: 640px) {
  .fh { padding-top: 36px; }
  .fh-stops { grid-template-columns: 1fr; }
  .fh-guards dl, .measured-grid { grid-template-columns: 1fr; gap: 0; }
  .measured-grid { gap: 20px; }
  .fh-line, .fh-guards, .fh-measured, .fh-end { margin-top: 72px; }
}
</style>
