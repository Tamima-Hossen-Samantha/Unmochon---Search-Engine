/* Landing page: the map of the clauses, the magnifying glass and the old and new rule. */
(function () {
  "use strict";
  const $ = s => document.querySelector(s), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), mix = (a, b, t) => a + (b - a) * t, ease = t => t * t * (3 - 2 * t);

  // ---- one dot for each clause, inside the border of Bangladesh; the colour is the ministry ----
  const COUNT = [3309, 7439, 4158], NIGHT = ["#e9483c", "#6fb27c", "#ffd84a"], DAY = ["#b3161c", "#1f6b3c", "#d39a00"], ALL = COUNT[0] + COUNT[1] + COUNT[2];
  const BANGLADESH = [[708,789,711,800,708,831,711,876,718,901,717,908,707,913,700,894,679,892,676,882,669,877,663,884,655,885,646,904,646,926,660,945,659,966,666,980,671,997,669,1000,651,967,648,954,640,948,626,927,626,904,611,878,616,872,622,872,617,860,624,848,623,834,619,845,616,845,616,836,613,838,611,834,617,826,613,826,617,820,603,821,608,812,606,810,611,805,605,809,596,767,596,761,598,762,596,760,594,766,590,755,594,741,589,734,599,729,604,713,601,713,600,724,586,734,592,740,589,746,586,745,579,716,568,695,548,667,534,654,539,632,534,646,528,650,528,657,517,654,521,658,508,660,514,662,515,666,501,667,501,663,492,662,494,667,489,669,502,673,504,677,498,691,483,696,477,693,466,670,469,686,456,688,444,670,437,669,435,662,431,660,420,628,405,605,412,570,410,561,403,558,401,539,406,533,419,531,419,525,418,522,413,522,417,526,416,530,411,528,402,532,400,520,406,514,400,513,394,515,393,520,382,517,385,521,397,524,398,539,394,550,358,542,347,536,348,540,368,552,374,560,398,567,403,577,403,583,400,578,401,596,396,602,393,601,394,597,377,606,391,635,382,635,371,651,373,655,366,656,375,661,379,658,384,663,387,676,388,682,379,687,376,702,384,686,389,686,398,695,404,722,398,745,385,756,376,773,368,768,373,752,369,737,368,750,372,755,358,782,352,808,339,819,325,816,321,812,325,810,327,797,323,806,315,811,311,809,313,795,320,788,324,776,333,766,341,765,345,756,344,752,339,763,330,767,314,788,307,785,314,773,314,763,320,758,316,759,305,778,305,788,302,790,297,786,288,739,309,702,295,719,288,715,290,724,282,740,288,770,284,774,276,774,284,780,283,789,290,803,277,814,269,812,265,815,254,810,253,798,248,808,261,822,256,828,245,826,244,836,236,827,234,817,240,805,241,780,246,766,240,751,245,745,249,729,237,751,242,769,238,787,235,788,236,771,228,754,229,742,226,736,226,768,229,762,232,770,228,782,233,792,232,801,224,812,225,823,215,834,209,829,212,799,207,790,208,802,200,817,196,816,198,827,194,837,198,840,197,843,191,846,185,844,186,835,181,818,176,822,169,818,164,800,166,785,161,775,164,756,153,737,156,736,152,729,152,709,146,694,141,692,145,686,138,660,144,644,137,638,127,620,129,603,146,581,124,575,117,578,105,573,103,566,116,533,114,531,109,536,94,518,85,515,85,509,81,507,86,470,98,468,108,459,106,447,109,439,105,438,101,430,104,416,113,409,111,397,99,388,95,396,71,392,59,383,13,361,10,345,6,338,0,336,4,318,10,315,18,302,15,290,28,285,34,296,45,298,55,285,63,267,65,244,83,247,95,243,119,249,124,242,140,248,138,244,141,243,142,235,150,229,150,226,137,224,124,215,121,209,123,198,118,192,112,189,112,192,97,197,92,193,79,191,71,180,64,178,62,165,58,160,46,153,37,142,32,139,16,144,10,135,8,121,20,101,18,91,22,82,47,69,51,55,64,44,74,46,68,29,52,24,49,30,45,27,54,2,58,1,60,13,99,36,97,38,100,44,108,50,97,59,100,61,113,57,125,68,133,59,144,67,155,66,157,61,153,56,149,57,147,50,138,47,135,40,138,34,144,32,153,40,159,41,160,46,168,50,168,53,163,53,163,57,172,83,185,89,189,96,207,107,211,104,215,107,228,106,236,113,239,102,247,94,240,91,246,85,241,84,241,79,248,78,246,70,254,68,254,79,264,81,269,101,281,110,275,115,282,118,274,133,282,168,276,207,279,227,293,225,328,240,370,251,386,247,418,250,422,247,436,252,500,242,530,252,551,249,562,255,579,247,624,245,638,253,647,254,655,262,666,263,694,288,696,294,693,299,678,304,664,294,654,294,655,314,644,351,635,362,636,377,628,383,611,382,614,392,603,388,604,402,600,419,590,415,589,408,577,406,575,421,567,419,561,409,559,422,550,431,520,429,516,447,506,448,497,461,495,485,484,493,484,497,491,502,484,509,493,532,499,537,503,552,508,555,505,561,512,599,521,605,519,574,525,571,533,579,544,616,553,621,554,625,559,619,571,618,587,600,579,569,590,548,604,540,609,532,606,493,622,507,642,491,649,506,653,495,659,496,658,512,666,544,673,555,674,568,670,587,675,628,685,638,689,659,696,668,697,693,708,757,708,761,702,764,708,789],[431,701,441,712,437,728,438,755,428,773,424,773,414,785,408,787,414,768,405,781,402,773,414,734,414,710,408,692,394,683,394,671,399,655,409,652,414,668,424,684,427,698,431,701],[609,826,616,852,614,867,603,869,600,874,596,868,599,862,596,832,599,827,603,829,601,839,605,832,603,824,609,823,609,826],[408,641,413,648,399,647,390,655,389,665,379,655,380,641,383,638,400,636,408,641],[392,775,383,780,384,772,403,758,400,768,399,763,395,782,389,787,386,784,392,775],[486,725,490,731,492,747,485,761,476,769,466,769,464,766,472,756,474,745,475,719,486,725],[400,788,402,796,386,809,390,807,387,803,389,795,400,788],[412,624,406,624,412,630,405,629,399,622,389,624,386,620,395,610,399,610,412,624],[404,713,401,713,403,709,410,721,410,725,408,720,407,723,407,733,404,713],[170,823,174,825,172,833,160,821,161,799,166,821,170,823],[375,779,383,789,382,795,372,803,369,796,372,779,375,779],[389,561,380,559,375,550,398,561,399,565,393,560,389,561],[536,686,550,704,549,717,537,715,530,702,529,697,536,686],[488,700,494,698,494,705,488,709,481,707,488,700]];  // Natural Earth (public domain), height 1000
  const canvas = $("#clauses"), pen = canvas.getContext("2d"), kind = new Uint8Array(ALL).fill(2).fill(1, 0, COUNT[0] + COUNT[1]).fill(0, 0, COUNT[0]);
  let seed = 7; const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (let i = ALL - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [kind[i], kind[j]] = [kind[j], kind[i]]; }
  function drawMap() {
    const W = canvas.clientWidth, H = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2); if (!W) return;
    canvas.width = W * dpr; canvas.height = H * dpr; pen.setTransform(dpr, 0, 0, dpr, 0, 0);
    const s = Math.min(H, W / .72), c = document.createElement("canvas"), g = c.getContext("2d", {willReadFrequently: true});
    c.width = Math.ceil(s * .72); c.height = Math.ceil(s); g.beginPath();
    BANGLADESH.forEach(p => { for (let i = 0; i < p.length; i += 2) g[i ? "lineTo" : "moveTo"](p[i] * s / 1000, p[i + 1] * s / 1000); g.closePath(); }); g.fill();
    const ink = g.getImageData(0, 0, c.width, c.height).data, inside = (x, y) => ink[(Math.floor(y) * c.width + Math.floor(x)) * 4 + 3] > 99;
    const grid = step => { const found = []; for (let y = step / 2; y < c.height; y += step) for (let x = step / 2; x < c.width; x += step) if (inside(x, y)) found.push(x, y); return found; };
    let low = .5, high = 12; for (let i = 0; i < 18; i++) { const m = (low + high) / 2; if (grid(m).length / 2 >= ALL) low = m; else high = m; }  // the finest grid with a place for every dot
    const spots = grid(low), left = (W - c.width) / 2, top = (H - c.height) / 2, colours = document.documentElement.classList.contains("dark") ? NIGHT : DAY;
    for (let i = 0; i < ALL; i++) { pen.fillStyle = colours[kind[i]]; pen.fillRect(left + spots[i * 2], top + spots[i * 2 + 1], low * .66, low * .66); }
  }
  new ResizeObserver(drawMap).observe(canvas); addEventListener("unmochon-theme", drawMap);

  // ---- magnifying glass ----
  const LINES = [[[.1455, .297, .608, .02]], [[.1455, .4065, .69, .021], [.1455, .4305, .036, .019]], [[.1455, .4613, .622, .021]]];  // left, top, width, height on the page
  const paper = $(".ld-paper"), lens = $(".ld-lens"), glass = $(".ld-glass > div");
  let line = 1, since = 0, hand = null, lensX = .3, lensY = .4;
  document.querySelectorAll(".ld-marks").forEach(box => LINES.forEach((parts, n) => parts.forEach(([x, y, w, h]) => {
    const i = document.createElement("i"); i.dataset.line = n;
    Object.assign(i.style, {left: x * 100 + "%", top: y * 100 + "%", width: w * 100 + "%", height: h * 100 + "%"}); box.append(i);
  })));
  function choose(n) {
    line = n; since = performance.now(); hand = null;
    document.querySelectorAll(".ld-questions button").forEach((b, i) => b.setAttribute("aria-pressed", i === n));
    wake();
  }
  document.querySelectorAll(".ld-questions button").forEach((b, i) => b.addEventListener("click", () => choose(i)));
  paper.addEventListener("pointermove", event => {
    const box = paper.getBoundingClientRect(); hand = [clamp((event.clientX - box.left) / box.width, 0, 1), clamp((event.clientY - box.top) / box.height, 0, 1)]; wake();
  });
  paper.addEventListener("pointerleave", () => { hand = null; since = performance.now() - 900; });
  function magnify(now) {
    const [x, y, w, h] = LINES[line][0], along = still ? 1 : ease(clamp((now - since - 700) / 2600, 0, 1));  // the glass reads along the line
    const [toX, toY] = hand || [mix(x + .06, x + w - .1, along), y + h / 2], quick = still ? 1 : hand ? .35 : .1;
    lensX = mix(lensX, toX, quick); lensY = mix(lensY, toY, quick);
    lens.style.left = lensX * 100 + "%"; lens.style.top = lensY * 100 + "%";
    glass.style.transform = `translate(${-lensX * 100}%, ${-lensY * 100}%)`;
    document.querySelectorAll(".ld-marks i").forEach(i => {
      const mine = +i.dataset.line === line, second = i.previousSibling && i.previousSibling.dataset.line === i.dataset.line;
      i.style.opacity = mine ? 1 : 0; i.style.transform = `scaleX(${mine ? (second ? +(along > .98) : clamp(along * 1.12, 0, 1)) : 0})`;
    });
  }

  // ---- old and new rule ----
  $("#uncover").addEventListener("input", event => { event.target.parentNode.style.setProperty("--cut", event.target.value + "%"); });

  // ---- the line in the menu stands under the section that is being read ----
  const menu = $(".ld-top nav"), links = [...menu.querySelectorAll("a")], underline = $(".ld-line");
  function follow() {
    const end = innerHeight + scrollY >= document.documentElement.scrollHeight - 4;
    const here = end ? links.at(-1) : links.findLast(a => $(a.hash).getBoundingClientRect().top < innerHeight * .45);
    links.forEach(a => { if (a === here) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
    underline.style.opacity = here ? 1 : 0;
    if (here) underline.style.transform = `translateX(${here.offsetLeft}px) scaleX(${here.offsetWidth})`;
  }
  addEventListener("scroll", follow, {passive: true}); new ResizeObserver(follow).observe(menu);

  // ---- the glass moves only while the page is on the screen ----
  let ticking = false, visible = false;
  function tick(now) { magnify(now); if (visible) requestAnimationFrame(tick); else ticking = false; }
  function wake() { if (!ticking) { ticking = true; requestAnimationFrame(tick); } }
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) wake(); }).observe(paper);
  new IntersectionObserver(([e], me) => { if (e.isIntersecting) { choose(1); me.disconnect(); } }, {threshold: .15}).observe(paper);
}());
