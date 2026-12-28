// An interactive single-source Sankey. Allocate exactly the same width at both ends.
export default function ({ parentElement, data, setTriggerValue }) {
  const frame = parentElement.querySelector(".frame");
  const NS = "http://www.w3.org/2000/svg";
  function draw() {
    const w = Math.floor(frame.getBoundingClientRect().width);
    if (!w) return;
    const narrow = w < 560,
      small = w < 720;
    const rows = data.rows,
      n = rows.length;
    const bar = narrow ? 6 : 9,
      x = narrow ? 6 : small ? 82 : 122;
    const col = narrow ? Math.max(56, w - 200) : small ? w * 0.43 : w * 0.48;
    const rowH = narrow ? 46 : 42,
      H = Math.max(190, n * rowH + 42);
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("width", "100%");
    svg.setAttribute("height", H);
    svg.setAttribute("viewBox", "0 0 " + w + " " + H);
    svg.style = "display:block;overflow:visible";
    frame.replaceChildren(svg);
    const make = (kind, attrs, par = svg, txt = "") => {
      const el = document.createElementNS(NS, kind);
      for (const [key, value] of Object.entries(attrs))
        el.setAttribute(key, value);
      if (txt) el.textContent = txt;
      par.appendChild(el);
      return el;
    };
    const label = (
      x,
      y,
      t,
      size,
      fill = "#344d47",
      weight = 500,
      anchor = "start",
      par = svg,
    ) =>
      make(
        "text",
        {
          x,
          y,
          "font-size": size,
          fill,
          "font-weight": weight,
          "text-anchor": anchor,
        },
        par,
        t,
      );
    const sub = "#657e77",
      ink = "#162f2d";
    const total = rows.reduce((sum, r) => sum + r.amount, 0);
    const fmt = (a) =>
      a < 0.005
        ? "<0.01"
        : a.toLocaleString("en-US", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          });
    const mid = (H + 25) / 2;
    const space = H - 39,
      thickness = space * 0.56,
      gap = (space - thickness) / Math.max(n - 1, 1);
    const srcY = mid - thickness / 2;
    const pos = col + bar + 12;
    if (!narrow) {
      label(0, 16, "Source", 10, sub, 700);
      label(0, mid - 4, data.title, small ? 11 : 13, ink, 600);
      label(0, mid + 17, fmt(total), small ? 14 : 18, ink, 700);
    }
    label(narrow ? 0 : pos, 16, data.heading, 10, sub, 700);
    label(w - (small ? 4 : 102), 16, "Points", 10, sub, 700, "end");
    if (!small) label(w - 5, 16, "Share", 10, sub, 700, "end");
    make("rect", {
      x,
      y: srcY,
      width: bar,
      height: thickness,
      rx: 2,
      fill: "#116654",
    });
    let y = srcY,
      ty = n === 1 ? srcY : 32;
    const blocks = [];
    for (let i = 0; i < n; i++) {
      const r = rows[i],
        dy = (thickness * r.amount) / total;
      blocks.push({ r, dy, from: y, to: ty, center: ty + dy / 2 });
      y += dy;
      ty += dy + gap;
    }
    // Move only the labels if small flows cluster together.
    const spacing = Math.min(narrow ? 35 : 30, space / n);
    for (let i = 0; i < n; i++) {
      const prev = blocks[i - 1];
      blocks[i].line = Math.max(
        blocks[i].center,
        prev ? prev.line + spacing : 43,
      );
    }
    for (let i = n - 1; i >= 0; i--)
      blocks[i].line = Math.min(
        blocks[i].line,
        i < n - 1 ? blocks[i + 1].line - spacing : H - 13,
      );
    const all = [];
    for (const { r, dy, from, to, center, line } of blocks) {
      const g = make("g", {
        role: "button",
        tabindex: "0",
        "aria-label": r.label + " " + fmt(r.amount) + " points",
      });
      all.push(g);
      const bg = make(
        "rect",
        {
          x: col - 1,
          y: line - spacing / 2,
          width: w - col + 1,
          height: spacing,
          rx: 6,
          fill: r.color,
          opacity: 0,
        },
        g,
      );
      const a = x + bar,
        b = col,
        c = (a + b) * 0.5;
      const d =
        "M" +
        a +
        "," +
        from +
        " C" +
        c +
        "," +
        from +
        " " +
        c +
        "," +
        to +
        " " +
        b +
        "," +
        to +
        " v" +
        dy +
        " C" +
        c +
        "," +
        (to + dy) +
        " " +
        c +
        "," +
        (from + dy) +
        " " +
        a +
        "," +
        (from + dy) +
        " Z";
      const selected = data.selected === r.label;
      const path = make(
        "path",
        { d, fill: r.color, opacity: selected ? 0.82 : 0.47 },
        g,
      );
      make(
        "rect",
        {
          x: col,
          y: to,
          width: bar,
          height: Math.max(0.7, dy),
          rx: 1.5,
          fill: r.color,
        },
        g,
      );
      if (Math.abs(center - line) > 3)
        make(
          "path",
          {
            d: "M" + (col + bar) + "," + center + " L" + (pos - 3) + "," + line,
            stroke: r.color,
            fill: "none",
          },
          g,
        );
      const maxChars = Math.max(
        6,
        Math.floor((w - pos - (small ? 70 : 180)) / (narrow ? 7.4 : 8.5)),
      );
      const title =
        r.label.length > maxChars
          ? r.label.slice(0, maxChars - 1) + "…"
          : r.label;
      label(
        pos,
        line + 4,
        title,
        narrow ? 12 : 13,
        ink,
        selected ? 700 : 500,
        "start",
        g,
      );
      label(
        w - (small ? 4 : 102),
        line + 4,
        fmt(r.amount),
        13,
        ink,
        650,
        "end",
        g,
      );
      if (!small)
        label(
          w - 5,
          line + 4,
          ((100 * r.amount) / total).toFixed(1) + "%",
          12,
          sub,
          500,
          "end",
          g,
        );
      make(
        "title",
        {},
        g,
        r.label +
          " · " +
          fmt(r.amount) +
          " · " +
          ((100 * r.amount) / total).toFixed(2) +
          "% · Inspect games",
      );
      const hi = (flag) => {
        all.forEach((item) =>
          item.setAttribute("opacity", flag && item !== g ? 0.43 : 1),
        );
        bg.setAttribute("opacity", flag || selected ? 0.08 : 0);
        path.setAttribute("opacity", flag || selected ? 0.82 : 0.47);
      };
      g.style.cursor = "pointer";
      g.onmouseenter = g.onfocus = () => hi(true);
      g.onmouseleave = g.onblur = () => hi(false);
      g.onclick = () => setTriggerValue("picked", r.label);
      g.onkeydown = (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          g.onclick();
        }
      };
      hi(false);
    }
  }
  let last = 0;
  const observer = new ResizeObserver(([entry]) => {
    if (last !== entry.contentRect.width) {
      last = entry.contentRect.width;
      draw();
    }
  });
  observer.observe(frame);
  draw();
  return () => observer.disconnect();
}
