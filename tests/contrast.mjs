// Sample computed colors in the actual rendering engine. Keep gradients,
// overlays and inactive controls explicit for visual adjudication.
export async function contrast(page, tag) {
  return page.evaluate((tag) => {
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    const colors = new Map();
    function rgba(s) {
      if (!colors.has(s)) {
        ctx.clearRect(0, 0, 1, 1);
        ctx.fillStyle = s;
        ctx.fillRect(0, 0, 1, 1);
        colors.set(s, Array.from(ctx.getImageData(0, 0, 1, 1).data));
      }
      return colors.get(s);
    }
    function over(f, b, a = 1) {
      return b.map((v, i) => v + (((f[i] - v) * f[3]) / 255) * a);
    }
    function luminance(rgb) {
      return rgb.reduce(
        (v, c, i) =>
          v +
          [0.2126, 0.7152, 0.0722][i] *
            (c <= 10.31475 ? c / 3294.6 : ((c / 255 + 0.055) / 1.055) ** 2.4),
        0.05,
      );
    }
    const samples = new Map();
    for (const el of document.querySelectorAll("body *")) {
      if (!el.getClientRects().length || el.closest(".srOnly,option,script"))
        continue;
      const style = getComputedStyle(el);
      if (style.visibility !== "visible") continue;
      const text = [...el.childNodes].some(
        (x) => x.nodeType === 3 && x.textContent.trim(),
      );
      const symbol = el.tagName === "svg";
      const component = el.matches(".chart button>span,.evTrack i");
      const focus =
        el.matches(":focus-visible") && style.outlineStyle !== "none";
      if (!(text || symbol || component || focus)) continue;
      let bg = [255, 255, 255],
        opacity = 1,
        gradient = false;
      const path = [];
      for (let x = el; x; x = x.parentElement) path.unshift(x);
      for (const x of path) {
        const st = getComputedStyle(x);
        opacity *= Number(st.opacity);
        if (x === el && component) continue;
        const color = rgba(st.backgroundColor);
        if (color[3] === 255) gradient = false;
        if (st.backgroundImage !== "none") gradient = true;
        bg = over(color, bg, Number(st.opacity));
      }
      const large =
        parseFloat(style.fontSize) >=
        (parseFloat(style.fontWeight) >= 700 ? 18.667 : 24);
      for (const [kind, color, threshold] of [
        ...(text ? [["text", style.color, large ? 3 : 4.5]] : []),
        ...(symbol ? [["icon", style.color, 3]] : []),
        ...(component ? [["bar", style.backgroundColor, 3]] : []),
        ...(focus ? [["focus", style.outlineColor, 3]] : []),
      ]) {
        const inactive = !!el.closest(":disabled");
        const fg = over(rgba(color), bg, opacity);
        const ratio = luminance(fg) / luminance(bg);
        const value = Math.max(ratio, 1 / ratio);
        const selector = path
          .slice(-3)
          .map((x) => x.localName + "." + [...x.classList].join("."))
          .join(" ");
        const key = [selector, kind, fg, bg, inactive, gradient].join("|");
        samples.set(key, {
          selector,
          kind,
          fg,
          bg,
          value,
          threshold,
          opacity,
          gradient,
          inactive,
          pass: inactive || value >= threshold,
        });
      }
    }
    return {
      tag,
      theme: document.documentElement.dataset.theme,
      samples: [...samples.values()],
    };
  }, tag);
}
