.pragma library
// 이름 검색: 띄어쓰기 · 대소문자 무시, 부분 일치, 한글 초성(ㄱㄴㄷ...) 검색.
var CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";

function norm(s) { return String(s || "").toLowerCase().replace(/[\s·.,:;'"!?()\[\]\-]/g, ""); }

function initials(s) {
    var out = "";
    for (var i = 0; i < s.length; i++) {
        var c = s.charCodeAt(i);
        if (c >= 0xAC00 && c <= 0xD7A3) out += CHO.charAt(Math.floor((c - 0xAC00) / 588));
        else out += s.charAt(i);
    }
    return out;
}

function isJamo(s) { return s.length > 0 && /^[ㄱ-ㅎ]+$/.test(s); }

// 일치 여부. 완성된 글자와 초성이 섞인 입력(예: "ㅇ우산")도 글자별로 맞춰 본다.
function matches(name, query) {
    var q = norm(query);
    if (q === "") return true;
    var n = norm(name);
    if (n.indexOf(q) >= 0) return true;
    if (isJamo(q)) return initials(n).indexOf(q) >= 0;
    if (/[ㄱ-ㅎ]/.test(q)) {  // 섞여 있으면 자리별 비교
        for (var st = 0; st + q.length <= n.length; st++) {
            var ok = true;
            for (var k = 0; k < q.length && ok; k++) {
                var qc = q.charAt(k), nc = n.charAt(st + k);
                ok = (/[ㄱ-ㅎ]/.test(qc)) ? initials(nc) === qc : qc === nc;
            }
            if (ok) return true;
        }
    }
    return false;
}

// 이름이 query 로 시작하면 앞으로 (안정 정렬)
function filter(items, query) {
    var q = norm(query), out = [];
    for (var i = 0; i < items.length; i++) if (matches(items[i], query)) out.push({ index: i, text: items[i], rank: (q !== "" && norm(items[i]).indexOf(q) === 0) ? 0 : 1 });
    if (q !== "") out.sort(function (a, b) { return a.rank - b.rank || a.index - b.index; });
    return out;
}
