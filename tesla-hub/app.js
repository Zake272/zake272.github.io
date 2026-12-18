const FEED_URL = "https://raw.githubusercontent.com/Zake272/zake272.github.io/tesla-data/feed.json";
const UPDATES_URL = "data/updates.json";
const NEWS_PAGE = 9;

const $ = (id) => document.getElementById(id);

const state = {
  releases: [],
  tags: [],
  activeTags: new Set(),
  query: "",
  year: "all",
  majorOnly: false,
  history: [],
  rangeDays: 60,
  newsShown: NEWS_PAGE,
  news: []
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function money(n) {
  if (n === null || n === undefined || isNaN(n)) return "--";
  return "$" + Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function compact(n) {
  if (!n) return "--";
  return Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(n);
}

function timeAgo(iso) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 60) return "just now";
  const mins = Math.floor(diff / 60);
  if (mins < 60) return mins + "m ago";
  const hours = Math.floor(mins / 60);
  if (hours < 24) return hours + "h ago";
  const days = Math.floor(hours / 24);
  if (days < 30) return days + "d ago";
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function prettyDate(iso, withYear = true) {
  const opts = { month: "short", day: "numeric" };
  if (withYear) opts.year = "numeric";
  return new Date(iso + "T12:00:00").toLocaleDateString("en-US", opts);
}

function signed(n, suffix = "") {
  const sign = n > 0 ? "+" : n < 0 ? "\u2212" : "";
  return sign + Math.abs(n).toFixed(2) + suffix;
}

async function loadJson(url) {
  const res = await fetch(url + (url.includes("?") ? "&" : "?") + "v=" + Math.floor(Date.now() / 300000), { cache: "no-store" });
  if (!res.ok) throw new Error(url + " returned " + res.status);
  return res.json();
}

function renderStock(stock) {
  if (!stock) {
    $("price").textContent = "--";
    $("hero-price").textContent = "--";
    $("asof").textContent = "Waiting on the first data refresh.";
    return;
  }
  const up = stock.change >= 0;
  const dir = up ? "up" : "down";
  const arrow = up ? "\u25B2 " : "\u25BC ";

  $("price").textContent = money(stock.price);
  const change = $("change");
  change.textContent = arrow + signed(stock.change) + " (" + signed(stock.change_pct, "%") + ")";
  change.className = "change mono " + dir;

  $("hero-price").textContent = money(stock.price);
  const heroChange = $("hero-change");
  heroChange.textContent = arrow + signed(stock.change_pct, "%") + " last session";
  heroChange.className = "stat-sub " + dir;

  const asOf = new Date(stock.as_of);
  $("asof").textContent = "As of " + asOf.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" });
  $("prev-close").textContent = money(stock.previous_close);
  $("day-range").textContent = stock.day_low && stock.day_high ? money(stock.day_low) + " \u2013 " + money(stock.day_high) : "--";
  $("year-range").textContent = stock.year_low && stock.year_high ? money(stock.year_low) + " \u2013 " + money(stock.year_high) : "--";
  $("volume").textContent = compact(stock.volume);
  $("stock-source").textContent = "Source: " + stock.source;

  state.history = stock.history || [];
  drawChart();
}

function drawChart() {
  const svg = $("chart");
  const ns = "http://www.w3.org/2000/svg";
  while (svg.firstChild) svg.removeChild(svg.firstChild);

  const points = state.history.slice(-state.rangeDays);
  if (points.length < 2) return;

  const w = 600;
  const h = 180;
  const pad = 8;
  const values = points.map((p) => p.c);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const x = (i) => (i / (points.length - 1)) * w;
  const y = (v) => pad + (1 - (v - min) / span) * (h - pad * 2);
  const up = values[values.length - 1] >= values[0];
  const color = up ? "#34d399" : "#f87171";

  let line = "";
  points.forEach((p, i) => {
    line += (i ? " L" : "M") + x(i).toFixed(1) + " " + y(p.c).toFixed(1);
  });

  const defs = document.createElementNS(ns, "defs");
  const grad = document.createElementNS(ns, "linearGradient");
  grad.setAttribute("id", "fade");
  grad.setAttribute("x1", "0");
  grad.setAttribute("x2", "0");
  grad.setAttribute("y1", "0");
  grad.setAttribute("y2", "1");
  [["0%", "0.28"], ["100%", "0"]].forEach(([offset, opacity]) => {
    const stop = document.createElementNS(ns, "stop");
    stop.setAttribute("offset", offset);
    stop.setAttribute("stop-color", color);
    stop.setAttribute("stop-opacity", opacity);
    grad.appendChild(stop);
  });
  defs.appendChild(grad);
  svg.appendChild(defs);

  const area = document.createElementNS(ns, "path");
  area.setAttribute("d", line + " L" + w + " " + h + " L0 " + h + " Z");
  area.setAttribute("fill", "url(#fade)");
  svg.appendChild(area);

  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", line);
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", color);
  path.setAttribute("stroke-width", "2");
  path.setAttribute("vector-effect", "non-scaling-stroke");
  path.setAttribute("stroke-linejoin", "round");
  svg.appendChild(path);

  const guide = document.createElementNS(ns, "line");
  guide.setAttribute("y1", "0");
  guide.setAttribute("y2", String(h));
  guide.setAttribute("stroke", "#5d6672");
  guide.setAttribute("stroke-dasharray", "3 3");
  guide.setAttribute("vector-effect", "non-scaling-stroke");
  guide.style.display = "none";
  svg.appendChild(guide);

  $("chart-start").textContent = prettyDate(points[0].t, false);
  $("chart-end").textContent = prettyDate(points[points.length - 1].t, false);

  let tip = document.querySelector(".chart-tip");
  if (!tip) {
    tip = el("div", "chart-tip mono");
    svg.parentNode.appendChild(tip);
  }
  tip.style.display = "none";

  svg.onpointermove = (e) => {
    const box = svg.getBoundingClientRect();
    const ratio = Math.min(Math.max((e.clientX - box.left) / box.width, 0), 1);
    const i = Math.round(ratio * (points.length - 1));
    const gx = x(i);
    guide.setAttribute("x1", String(gx));
    guide.setAttribute("x2", String(gx));
    guide.style.display = "";
    tip.textContent = prettyDate(points[i].t, false) + "  " + money(points[i].c);
    tip.style.display = "block";
    const left = (gx / w) * box.width + svg.offsetLeft;
    tip.style.left = Math.min(Math.max(left - tip.offsetWidth / 2, 0), svg.parentNode.clientWidth - tip.offsetWidth) + "px";
  };
  svg.onpointerleave = () => {
    guide.style.display = "none";
    tip.style.display = "none";
  };
}

function renderNews(news) {
  state.news = news || [];
  const list = $("news-list");
  list.replaceChildren();

  if (!state.news.length) {
    const li = el("li");
    li.appendChild(el("p", "note", "Headlines show up here after the first data refresh runs."));
    list.appendChild(li);
    $("news-more").hidden = true;
    return;
  }

  state.news.slice(0, state.newsShown).forEach((item, i) => {
    const li = el("li", i === 0 ? "lead" : "");
    const a = el("a");
    a.href = item.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    const meta = el("div", "meta");
    meta.appendChild(el("span", "src", item.source));
    meta.appendChild(el("span", "", "\u00B7"));
    const when = el("time", "", timeAgo(item.published));
    when.dateTime = item.published;
    meta.appendChild(when);
    a.appendChild(meta);
    a.appendChild(el("span", "title", item.title));
    li.appendChild(a);
    list.appendChild(li);
  });

  $("news-count").textContent = state.news.length + " headlines from the last week";
  $("news-more").hidden = state.newsShown >= state.news.length;
}

function renderRefreshed(updatedAt) {
  if (!updatedAt) {
    $("refreshed").textContent = "Pending";
    $("refreshed-exact").textContent = "First run coming soon";
    return;
  }
  $("refreshed").textContent = timeAgo(updatedAt);
  $("refreshed-exact").textContent = new Date(updatedAt).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function highlight(text, query) {
  const frag = document.createDocumentFragment();
  if (!query) {
    frag.appendChild(document.createTextNode(text));
    return frag;
  }
  const lower = text.toLowerCase();
  let start = 0;
  let hit = lower.indexOf(query, start);
  while (hit !== -1) {
    if (hit > start) frag.appendChild(document.createTextNode(text.slice(start, hit)));
    frag.appendChild(el("mark", "", text.slice(hit, hit + query.length)));
    start = hit + query.length;
    hit = lower.indexOf(query, start);
  }
  if (start < text.length) frag.appendChild(document.createTextNode(text.slice(start)));
  return frag;
}

function featureMatches(feature) {
  const tagOk = !state.activeTags.size || feature.tags.some((t) => state.activeTags.has(t));
  if (!tagOk) return false;
  if (!state.query) return true;
  const hay = (feature.name + " " + feature.detail + " " + feature.tags.join(" ")).toLowerCase();
  return hay.includes(state.query);
}

function releaseMatches(rel) {
  if (state.year !== "all" && !rel.date.startsWith(state.year)) return [];
  if (state.majorOnly && rel.type !== "major") return [];
  const headerHit = state.query && !state.activeTags.size && (rel.version + " " + rel.title).toLowerCase().includes(state.query);
  if (headerHit) return rel.highlights;
  return rel.highlights.filter(featureMatches);
}

function renderTimeline() {
  const box = $("timeline");
  box.replaceChildren();
  const filtering = state.query || state.activeTags.size;
  let shown = 0;
  let featureCount = 0;

  state.releases.forEach((rel, index) => {
    const feats = releaseMatches(rel);
    if (!feats.length) return;
    shown += 1;
    featureCount += feats.length;

    const wrap = el("article", "release " + rel.type);
    const card = el("div", "card");

    const head = el("div", "rel-head");
    head.appendChild(el("span", "version mono", rel.version));
    head.appendChild(el("span", "badge " + rel.type, rel.type === "major" ? "Major" : "Point"));
    const age = (Date.now() - new Date(rel.date + "T12:00:00").getTime()) / 86400000;
    if (age <= 14) head.appendChild(el("span", "badge new", "New"));
    const date = el("time", "rel-date", "First seen " + prettyDate(rel.date));
    date.dateTime = rel.date;
    head.appendChild(date);
    card.appendChild(head);

    const title = el("h3", "rel-title");
    title.appendChild(highlight(rel.title, state.query));
    card.appendChild(title);
    card.appendChild(el("p", "rel-sum", rel.summary));

    const list = el("ul", "features");
    const limit = filtering || index === 0 ? feats.length : 3;
    feats.forEach((f, i) => {
      const li = el("li");
      if (i >= limit) li.hidden = true;
      const top = el("div", "feat-top");
      const name = el("span", "feat-name");
      name.appendChild(highlight(f.name, state.query));
      top.appendChild(name);
      f.tags.forEach((t) => top.appendChild(el("span", "feat-tag", t)));
      li.appendChild(top);
      const detail = el("p", "feat-detail");
      detail.appendChild(highlight(f.detail, state.query));
      li.appendChild(detail);
      list.appendChild(li);
    });
    card.appendChild(list);

    const foot = el("div", "rel-foot");
    const hidden = feats.length - limit;
    if (hidden > 0) {
      const btn = el("button", "toggle-feats", "Show " + hidden + " more");
      btn.type = "button";
      btn.addEventListener("click", () => {
        const collapsed = list.querySelector("li[hidden]");
        list.querySelectorAll("li").forEach((li, i) => {
          li.hidden = collapsed ? false : i >= limit;
        });
        btn.textContent = collapsed ? "Show less" : "Show " + hidden + " more";
      });
      foot.appendChild(btn);
    } else {
      foot.appendChild(el("span"));
    }
    const src = el("a", "", "Full release notes \u2197");
    src.href = rel.source;
    src.target = "_blank";
    src.rel = "noopener noreferrer";
    foot.appendChild(src);
    card.appendChild(foot);

    wrap.appendChild(card);
    box.appendChild(wrap);
  });

  $("no-results").hidden = shown > 0;
  if (filtering) {
    $("update-count").textContent = featureCount + (featureCount === 1 ? " feature" : " features") + " in " + shown + (shown === 1 ? " release" : " releases");
  } else if (shown < state.releases.length) {
    $("update-count").textContent = shown + " of " + state.releases.length + " releases";
  } else {
    $("update-count").textContent = state.releases.length + " releases tracked";
  }
}

function buildFilters() {
  const years = [...new Set(state.releases.map((r) => r.date.slice(0, 4)))];
  const select = $("year-filter");
  select.appendChild(new Option("All years", "all"));
  years.forEach((y) => select.appendChild(new Option(y, y)));
  select.addEventListener("change", () => {
    state.year = select.value;
    renderTimeline();
  });

  const chips = $("tag-chips");
  state.tags.forEach((tag) => {
    const chip = el("button", "chip", tag);
    chip.type = "button";
    chip.setAttribute("aria-pressed", "false");
    chip.addEventListener("click", () => {
      if (state.activeTags.has(tag)) state.activeTags.delete(tag);
      else state.activeTags.add(tag);
      const on = state.activeTags.has(tag);
      chip.classList.toggle("on", on);
      chip.setAttribute("aria-pressed", String(on));
      renderTimeline();
    });
    chips.appendChild(chip);
  });

  let timer;
  $("update-search").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      state.query = e.target.value.trim().toLowerCase();
      renderTimeline();
    }, 120);
  });

  $("major-only").addEventListener("change", (e) => {
    state.majorOnly = e.target.checked;
    renderTimeline();
  });
}

function wireMarket() {
  document.querySelectorAll(".range").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".range").forEach((b) => b.classList.remove("on"));
      btn.classList.add("on");
      state.rangeDays = Number(btn.dataset.days);
      drawChart();
    });
  });
  $("news-more").addEventListener("click", () => {
    state.newsShown += NEWS_PAGE;
    renderNews(state.news);
  });
  let resizeTimer;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(drawChart, 150);
  });
}

async function initUpdates() {
  try {
    const data = await loadJson(UPDATES_URL);
    state.tags = data.tags;
    state.releases = data.releases.slice().sort((a, b) => b.date.localeCompare(a.date));
    const latest = state.releases[0];
    $("latest-version").textContent = latest.version;
    $("latest-title").textContent = latest.title + " \u00B7 " + prettyDate(latest.date, false);
    buildFilters();
    renderTimeline();
  } catch (err) {
    $("timeline").replaceChildren(el("p", "note", "Could not load the changelog right now."));
    console.error(err);
  }
}

async function initFeed() {
  try {
    const feed = await loadJson(FEED_URL);
    renderStock(feed.stock);
    renderNews(feed.news);
    renderRefreshed(feed.updated_at);
  } catch (err) {
    renderStock(null);
    renderNews([]);
    renderRefreshed(null);
    console.error(err);
  }
}

wireMarket();
initUpdates();
initFeed();
