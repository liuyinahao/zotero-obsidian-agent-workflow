/* This page provides an HTML document for Mermaid's SVG layout. */
mermaid.initialize({
  startOnLoad: false,
  securityLevel: "strict",
  htmlLabels: false,
  maxTextSize: 12000,
  maxEdges: 150,
  suppressErrorRendering: true,
});
window.zoaRenderDiagram = async (id, source) => {
  const result = await mermaid.render(id, source);
  return result.svg;
};
