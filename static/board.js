"use strict";
const $ = selector => document.querySelector(selector);
const store = {
  get(key, fallback = "") {
    try { return JSON.parse(localStorage.getItem("jn:" + key)) ?? fallback; }
    catch { return fallback; }
  },
  set(key, value) {
    try {
      if (value == null) localStorage.removeItem("jn:" + key);
      else localStorage.setItem("jn:" + key, JSON.stringify(value));
      return true;
    } catch { return false; }
  }
};
const params = new URLSearchParams(location.search);
const currentName = () => store.get("author");
const savedIds = () => store.get("bookmarks", []);
const account = $("#account");
const accountName = account.querySelector("input");
const view = params.get("view");
const currentTab = location.pathname === "/assistant" ? "ai" : view === "mine" ? "mine" : "board";
$('[data-tab="' + currentTab + '"]').setAttribute("aria-current", "page");

function displayName(name) {
  document.querySelectorAll("#profile, .byline .avatar").forEach(el => {
    el.textContent = Array.from(name)[0] || "나";
  });
}
displayName(currentName());
$("#profile").onclick = () => {
  account.returnValue = "";
  accountName.value = currentName();
  account.showModal();
};
account.addEventListener("close", () => {
  if (account.returnValue !== "save") return;
  const name = accountName.value.trim();
  store.set("author", name);
  displayName(name);
  const field = $('input[name="author"]');
  if (field) {
    field.value = name;
    field.dispatchEvent(new Event("input", { bubbles: true }));
  }
  if ($("#posts")) location.reload();
});
const authorInput = $('input[name="author"]');
if (authorInput) {
  authorInput.value = currentName();
  authorInput.addEventListener("input", () => displayName(authorInput.value.trim()));
  authorInput.form.addEventListener("submit", e => {
    for (const field of e.target.querySelectorAll("[required]")) {
      if (!field.value.trim()) {
        e.preventDefault();
        field.focus();
        field.setCustomValidity("내용을 입력해 주세요.");
        field.reportValidity();
        field.addEventListener("input", () => field.setCustomValidity(""), {once: true});
        return;
      }
    }
    store.set("author", authorInput.value.trim());
  });
}

function board() {
  const name = currentName(), bookmarks = new Set(savedIds());
  const posts = Array.from($("#posts").children).map((item, index) => {
    const data = item.dataset;
    const tags = JSON.parse(data.tags);
    const comments = name ? JSON.parse(data.commenters).filter(n => n === name).length : 0;
    return {item, index, tags, comments, saved: bookmarks.has(data.id),
      mine: name && data.author === name, count: Number(data.comments),
      text:[item.querySelector("h2").textContent, data.author, ...tags].join(" ").toLowerCase()};
  });
  const headings = {mine:"내가 쓴 글", saved:"저장한 글", comments:"내 댓글이 있는 글"};
  if (Object.hasOwn(headings, view)) $("#view-heading").textContent = headings[view];
  $("#draft-count").textContent = store.get("draft") ? 1 : 0;
  $("#saved-count").textContent = posts.filter(p => p.saved).length;
  $("#comment-count").textContent = posts.reduce((sum, p) => sum + p.comments, 0);
  let tag = "", page = 0;
  const pageSize = 5;
  function draw() {
    const query = $("#query").value.trim().toLowerCase();
    const order = $("#order").value;
    const filtered = posts.filter(p => (!Object.hasOwn(headings, view) || p[view]) &&
      (!tag || p.tags.includes(tag)) && p.text.includes(query));
    if (order === "old") filtered.reverse();
    if (order === "comments") filtered.sort((a, b) => b.count - a.count);
    const pages = Math.ceil(filtered.length / pageSize);
    page = Math.max(0, Math.min(page, pages - 1));
    $("#posts").replaceChildren(...filtered.slice(page * pageSize, (page + 1) * pageSize).map(p => p.item));
    $("#empty").hidden = filtered.length !== 0;
    $("#empty").textContent = !name && (view === "mine" || view === "comments")
      ? "오른쪽 위 프로필에서 작성자 이름을 설정해 주세요." : "해당하는 글이 없어요.";
    $(".pagination").hidden = pages < 2;
    $("#page").textContent = (page + 1) + " / " + pages;
    $("#prev").disabled = page === 0;
    $("#next").disabled = page + 1 >= pages;
  }
  const reset = () => { page = 0; draw(); };
  $("#query").oninput = reset;
  $("#order").onchange = reset;
  for (const button of document.querySelectorAll("[data-tag]")) {
    button.onclick = () => {
      tag = button.dataset.tag;
      for (const tab of document.querySelectorAll("[data-tag]"))
        tab.setAttribute("aria-pressed", String(tab === button));
      reset();
    };
  }
  function move(delta) {
    page += delta;
    draw();
    if ($(".feed").getBoundingClientRect().top < 0) $(".feed").scrollIntoView();
  }
  $("#prev").onclick = () => move(-1);
  $("#next").onclick = () => move(1);
  draw();
}

function detail() {
  const id = $("article").dataset.id, bookmark = $("#bookmark");
  const update = () => {
    const saved = savedIds().includes(id);
    bookmark.setAttribute("aria-pressed", String(saved));
    bookmark.setAttribute("aria-label", saved ? "저장 취소" : "글 저장");
  };
  update();
  bookmark.onclick = () => {
    const saved = new Set(savedIds());
    if (saved.has(id)) saved.delete(id); else saved.add(id);
    if (!store.set("bookmarks", [...saved])) $("#summary").textContent = "브라우저에 저장할 수 없어요.";
    update();
  };
  const draft = store.get("draft", null);
  if (draft && params.get("draft") === "1") {
    $("#draft-link").hidden = false;
    $("#from-draft").hidden = false;
    $("#comment").elements.body.value = draft.body;
    authorInput.value = draft.author;
    displayName(draft.author);
  }
  const summary = $("#summary"), button = $("#summarize");
  button.onclick = async () => {
    button.disabled = true;
    summary.textContent = "본문과 댓글을 요약하고 있어요.";
    try {
      const res = await fetch(button.dataset.url, {method:"POST"});
      const result = await res.json();
      summary.textContent = res.ok ? result.summary : result.error;
    } catch { summary.textContent = "요약을 불러오지 못했어요. 다시 시도해 주세요."; }
    finally { button.disabled = false; }
  };
}
if ($("#posts")) board();
if ($("#comment")) detail();
window.addEventListener("pageshow", e => {
  if (e.persisted && $("#posts")) location.reload();
});
