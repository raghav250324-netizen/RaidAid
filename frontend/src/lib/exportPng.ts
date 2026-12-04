/** Renders the Blueprint map (screenshot plus overlay) to a PNG and downloads it.
 * The live SVG is cloned, the screenshot is inlined, and CSS variables are replaced by their values,
 * because an SVG drawn into a canvas cannot see the page's stylesheet. */
async function toDataUrl(url: string): Promise<string> {
  const blob = await (await fetch(url)).blob();
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result as string);
    r.onerror = () => reject(new Error("Could not read the screenshot."));
    r.readAsDataURL(blob);
  });
}

export async function exportBlueprintPng(
  svg: SVGSVGElement,
  size: [number, number],
  filename: string,
): Promise<void> {
  const [w, h] = size;
  const clone = svg.cloneNode(true) as SVGSVGElement;
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", String(w));
  clone.setAttribute("height", String(h));
  clone.setAttribute("viewBox", `0 0 ${w} ${h}`);
  clone.querySelector("[data-zoom-group]")?.removeAttribute("transform"); // export the whole image, not the zoomed view
  for (const img of Array.from(clone.querySelectorAll("image"))) {
    const href = img.getAttribute("href");
    if (href && !href.startsWith("data:")) img.setAttribute("href", await toDataUrl(href));
  }
  const styles = getComputedStyle(document.documentElement);
  const markup = new XMLSerializer()
    .serializeToString(clone)
    .replace(
      /var\((--[\w-]+)\)/g,
      (_, name: string) => styles.getPropertyValue(name).trim() || "currentColor",
    );

  const image = new Image();
  const loaded = new Promise<void>((resolve, reject) => {
    image.onload = () => resolve();
    image.onerror = () => reject(new Error("Could not render the blueprint."));
  });
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(markup)}`;
  await loaded;

  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  canvas.getContext("2d")!.drawImage(image, 0, 0, w, h);
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) throw new Error("Could not create the image.");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}
