document.addEventListener("DOMContentLoaded", () => {
  if (typeof mermaid === "undefined") {
    return;
  }

  mermaid.initialize({
    startOnLoad: true,
    securityLevel: "strict",
    themeVariables: {
      fontSize: "22px",
    },
    flowchart: {
      nodeSpacing: 60,
      rankSpacing: 80,
      padding: 20,
      useMaxWidth: false,
    },
  });
});
