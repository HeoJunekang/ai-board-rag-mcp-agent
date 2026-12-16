"use strict";
const form = $("#draft"), titleField = form.elements.title, tagField = form.elements.tags;
let review = null, before = null;
const fields = ["title", "author", "body", "tags"];
const readDraft = () => Object.fromEntries(fields.map(key => [key, form.elements[key].value]));
const parseTags = value => [...new Set(value.split(",").map(t => t.trim()).filter(Boolean))];
const savedDraft = store.get("draft", null);
if (savedDraft) {
  for (const key of fields) form.elements[key].value = savedDraft[key] || "";
  displayName(authorInput.value);
}
function fitTitle() {
  titleField.style.height = "auto";
  titleField.style.height = titleField.scrollHeight + "px";
}
function save() {
  const data = readDraft();
  const hasText = data.title || data.body || data.tags;
  const ok = store.set("draft", hasText ? data : null);
  $("#autosave").textContent = !ok ? "임시 저장 불가" : hasText ? "✓ 임시 저장됨" : "";
}
function chips() {
  const tags = parseTags(tagField.value);
  $("#tags").replaceChildren();
  tagField.placeholder = tags.length ? "＋" : "＋ 태그 추가 (쉼표로 구분)";
  for (const tag of tags) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip";
    chip.textContent = tag;
    chip.disabled = !!review;
    chip.setAttribute("aria-label", tag + " 태그 삭제");
    chip.onclick = () => {
      tagField.value = tags.filter(t => t !== tag).join(", ");
      chips(); save();
    };
    $("#tags").append(chip);
  }
  tagField.hidden = !!review || (tags.length > 0 && document.activeElement !== tagField);
  if (tagField.hidden && !review) {
    const add = document.createElement("button");
    add.type = "button";
    add.textContent = "＋";
    add.setAttribute("aria-label", "태그 편집");
    add.onclick = () => {
      tagField.hidden = false;
      tagField.value = tags.join(", ") + ", ";
      tagField.focus();
      $("#tags").replaceChildren();
    };
    $("#tags").append(add);
  }
}
tagField.addEventListener("blur", () => {
  if (review) return;
  tagField.value = parseTags(tagField.value).join(", ");
  chips(); save();
});
tagField.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); tagField.blur(); }
});
form.addEventListener("input", save);
titleField.addEventListener("input", fitTitle);
window.addEventListener("resize", fitTitle);
fitTitle(); chips();
if (savedDraft) $("#autosave").textContent = "✓ 임시 저장됨";

function setMode(on) {
  $(".editor").classList.toggle("reviewing", on);
  $("h1").textContent = on ? "내 질문" : "어떤 점이 궁금한가요?";
  for (const selector of ["#review-panel","#return","#ready",".review-actions"])
    $(selector).hidden = !on;
  $(".editor-actions").hidden = $(".backlink").hidden = on;
  for (const key of fields) form.elements[key].readOnly = on;
  fitTitle(); chips();
}
function actions() {
  const recommendReply = review.recommend_reply && !before;
  $("#publish").className = "btn grow " + (recommendReply ? "light" : "primary");
  $("#reply").className = "btn " + (recommendReply ? "primary" : "light");
  $("#apply").textContent = before ? "되돌리기" : $("#apply").dataset.label;
}
function show(data) {
  review = data;
  before = null;
  setMode(true);
  $("#verdict").textContent = data.verdict;
  $("#action-title").textContent = data.recommend_reply ? "댓글로 이어서\n물어보는 건 어때요?" :
    data.sources.length ? "새 질문으로 올려보세요" : "중복 여부를 판단하기 어려워요";
  $("#reason").textContent = [...new Set([data.assessment, data.reason])].filter(Boolean).join(" ");
  $("#refs").replaceChildren();
  data.sources.forEach((source, index) => {
    const link = document.createElement("a"), meta = document.createElement("small");
    link.href = source.url;
    meta.textContent = "참고 글 #" + (index+1) + " · 댓글 " + source.comments + "개";
    link.append(meta, document.createTextNode(source.title));
    $("#refs").append(link);
  });
  $("#reply").hidden = !data.sources.length;
  if (data.sources.length) $("#reply").href = data.sources[0].url + "?draft=1#comment";
  $("#proposal").textContent = data.title;
  $("#proposed-tags").replaceChildren();
  for (const tag of data.tags) {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = "＋ " + tag;
    $("#proposed-tags").append(chip);
  }
  $("#apply").hidden = !data.tags.length && data.title === titleField.value;
  $("#apply").dataset.label = data.title === titleField.value ? "태그 적용" :
    data.tags.length ? "제목과 태그 적용" : "제목 적용";
  $("#tools").textContent = "사용한 도구 · " + data.tools.join(" · ") + (data.warning ? " / " + data.warning : "");
  actions();
  $("#action-title").focus({preventScroll:true});
  window.scrollTo(0,0);
}
$("#apply").onclick = () => {
  if (before) {
    titleField.value = before.title;
    tagField.value = before.tags;
    before = null;
  } else {
    before = readDraft();
    titleField.value = review.title;
    tagField.value = [...new Set([...parseTags(tagField.value),...review.tags])].join(", ");
  }
  actions(); chips(); fitTitle(); save();
};
$("#revise").onclick = $("#return").onclick = () => {
  review = before = null;
  setMode(false);
  titleField.focus();
};
$("#review").onclick = async () => {
  if (!form.reportValidity()) return;
  const data = readDraft();
  if (![data.body,data.author,data.title].every(s => s.trim())) {
    $("#notice").textContent = "작성자, 제목과 내용을 입력해 주세요."; return;
  }
  save();
  $("#notice").textContent = "비슷한 글을 찾고 제목과 태그를 점검하고 있어요.";
  $("#review").disabled = true;
  try {
    const res = await fetch("/api/agent/run", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({action:"review",title:data.title,body:data.body})
    });
    const result = await res.json();
    if (!res.ok) { $("#notice").textContent = result.error; return; }
    if (data.title !== titleField.value || data.body !== form.elements.body.value) {
      $("#notice").textContent = "내용이 바뀌었어요. 다시 점검해 주세요."; return;
    }
    $("#notice").textContent = "";
    show(result);
  } catch { $("#notice").textContent = "점검을 마치지 못했어요. 초안을 확인하고 다시 시도해 주세요."; }
  finally { $("#review").disabled = false; }
};
form.addEventListener("submit", async e => {
  if (e.defaultPrevented) return;
  e.preventDefault();
  const data = readDraft();
  const storedAtSubmit = JSON.stringify(data);
  data.tags = parseTags(data.tags);
  const buttons = form.querySelectorAll("button[type=submit]");
  buttons.forEach(btn => btn.disabled = true);
  try {
    const res = await fetch("/api/posts", {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)
    });
    const result = await res.json();
    if (!res.ok) { $("#notice").textContent = result.error; return; }
    if (storedAtSubmit === JSON.stringify(readDraft())) store.set("draft", null);
    location.replace("/posts/" + encodeURIComponent(result.id) + "?created=1");
  } catch { $("#notice").textContent = "등록 여부를 확인하지 못했어요. 목록을 먼저 확인해 주세요."; }
  finally { buttons.forEach(btn => btn.disabled = false); }
});
