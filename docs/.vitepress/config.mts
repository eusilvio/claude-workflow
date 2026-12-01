import { defineConfig } from "vitepress";
import { withMermaid } from "vitepress-plugin-mermaid";

const REPO = "https://github.com/eusilvio/claude-workflow";

const ptSidebar = [
  {
    text: "Começando",
    items: [
      { text: "Introdução", link: "/guide/introducao" },
      { text: "Instalação", link: "/guide/instalacao" },
      { text: "Como funciona", link: "/guide/como-funciona" },
      { text: "Comandos", link: "/guide/comandos" },
    ],
  },
  {
    text: "Conceitos",
    items: [
      { text: "Critérios executáveis", link: "/guide/criterios" },
      { text: "O QA aprende com o projeto", link: "/guide/qa-aprende" },
      { text: "Codemap", link: "/guide/codemap" },
      { text: "Cérebro do repo", link: "/guide/cerebro" },
    ],
  },
  {
    text: "Operação",
    items: [
      { text: "Modelos e custo", link: "/guide/modelos" },
      { text: "Opções", link: "/guide/opcoes" },
      { text: "Guardrails", link: "/guide/guardrails" },
      { text: "O que o seu repo precisa ter", link: "/guide/requisitos" },
      { text: "Medição", link: "/guide/medicao" },
    ],
  },
  {
    text: "Mais",
    items: [
      { text: "Referência", link: "/guide/referencia" },
      { text: "FAQ", link: "/guide/faq" },
      { text: "Changelog", link: "/changelog" },
    ],
  },
];

export default withMermaid(
  defineConfig({
    title: "flow",
    base: "/claude-workflow/",
    cleanUrls: true,
    appearance: "dark",
    lastUpdated: true,
    ignoreDeadLinks: false,

    head: [
      ["link", { rel: "icon", type: "image/svg+xml", href: "/claude-workflow/favicon.svg" }],
      ["meta", { name: "theme-color", content: "#0b0d12" }],
      ["link", { rel: "preconnect", href: "https://fonts.googleapis.com" }],
      ["link", { rel: "preconnect", href: "https://fonts.gstatic.com", crossorigin: "" }],
      [
        "link",
        {
          rel: "stylesheet",
          href: "https://fonts.googleapis.com/css2?family=Overpass:wght@400;600;700;800&display=swap",
        },
      ],
      ["meta", { property: "og:type", content: "website" }],
      ["meta", { property: "og:site_name", content: "flow" }],
      ["meta", { property: "og:image", content: "https://eusilvio.github.io/claude-workflow/icon.png" }],
    ],

    themeConfig: {
      logo: "/logo.svg",
      siteTitle: "flow",
      search: {
        provider: "local",
        options: {
          locales: {
            root: {
              translations: {
                button: { buttonText: "Buscar", buttonAriaLabel: "Buscar" },
                modal: {
                  displayDetails: "Exibir detalhes",
                  resetButtonTitle: "Limpar busca",
                  backButtonTitle: "Voltar",
                  noResultsText: "Nenhum resultado para",
                  footer: { selectText: "selecionar", navigateText: "navegar", closeText: "fechar" },
                },
              },
            },
          },
        },
      },
      socialLinks: [{ icon: "github", link: REPO }],
    },

    locales: {
      root: {
        label: "Português (BR)",
        lang: "pt-BR",
        description:
          "Plugin do Claude Code: uma frase vira issue especificada, PR implementado e QA aprovado, cada etapa num agente diferente. Merge sempre humano.",
        themeConfig: {
          nav: [
            { text: "Guia", link: "/guide/introducao", activeMatch: "/guide/" },
            { text: "Comandos", link: "/guide/comandos" },
            { text: "Medição", link: "/guide/medicao" },
            { text: "Changelog", link: "/changelog" },
          ],
          sidebar: { "/guide/": ptSidebar, "/changelog": ptSidebar },
          docFooter: { prev: "Anterior", next: "Próxima" },
          outline: { label: "Nesta página", level: [2, 3] },
          lastUpdated: { text: "Atualizado em" },
          darkModeSwitchLabel: "Aparência",
          lightModeSwitchTitle: "Mudar para tema claro",
          darkModeSwitchTitle: "Mudar para tema escuro",
          sidebarMenuLabel: "Menu",
          returnToTopLabel: "Voltar ao topo",
          langMenuLabel: "Idioma",
          notFound: {
            title: "Página não encontrada",
            quote: "Nenhum agente achou essa página. Nem o QA.",
            linkText: "Voltar para o início",
          },
          footer: {
            message: "Publicado sob a licença MIT.",
            copyright: "© 2026-presente Silvio Campos",
          },
        },
      },

      en: {
        label: "English (US)",
        lang: "en-US",
        description:
          "Claude Code plugin: one sentence becomes a specified issue, an implemented PR and an approved QA, each stage in a separate agent. Merging stays human.",
        themeConfig: {
          nav: [
            { text: "Overview", link: "/en/guide/overview" },
            { text: "Full guide (pt-BR)", link: "/guide/introducao" },
          ],
          sidebar: {
            "/en/": [
              {
                text: "Guide",
                items: [
                  { text: "Overview", link: "/en/guide/overview" },
                  { text: "Install", link: "/en/guide/overview#install" },
                  { text: "Commands", link: "/en/guide/overview#commands" },
                  { text: "What the plugin runs", link: "/en/guide/overview#what-the-plugin-runs" },
                  { text: "Options", link: "/en/guide/overview#options" },
                ],
              },
            ],
          },
          footer: {
            message: "Released under the MIT License.",
            copyright: "© 2026-present Silvio Campos",
          },
        },
      },
    },
  }),
);
