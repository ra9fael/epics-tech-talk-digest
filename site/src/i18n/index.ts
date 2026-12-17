import type { Lang } from "../types";

// English is the default UI language; zh is tier 0 alongside it,
// ja/ko/fr/de/ru are tier 1 (machine-translated summaries, labelled).
export const LANGS: Array<[Lang, string]> = [
  ["en", "English"],
  ["zh", "中文"],
  ["ja", "日本語"],
  ["ko", "한국어"],
  ["fr", "Français"],
  ["de", "Deutsch"],
  ["ru", "Русский"],
];

export interface UiStrings {
  read: string; back: string; search: string; copyLink: string; copied: string; shortcuts: string; visits: string; visitors: string; filterAll: string; noResults: string;
  statusOpen: string; statusAnswered: string; statusAction: string;
  statusAnnounced: string; statusUnknown: string;
  newBadge: string; newSince: string;
  startedBy: string; latestReply: string; participants: string;
  msgCount: string; peopleCount: string; showAll: string; collapse: string;
  laterReply: string; sortActivity: string; sortNewest: string;
  sortReplies: string; today: string; yesterday: string;
  tagsLabel: string; updatedToday: string;
  expandAll: string; foldAll: string;
  showOriginal: string; hideOriginal: string; originalNote: string;
  originalTruncated: string;
  widthLabel: string; widthNarrow: string; widthMedium: string; widthWide: string;
  nav: string; navOfficial: string; navLists: string; navCode: string; navAbout: string;
  disclaimer: string; chain: string; title: string; updated: string;
  topics: string; messages: string; total: string; originals: string;
  outcome: string; loading: string; empty: string; noData: string;
  noAi: string; mt: string;
}

export const STRINGS: Record<Lang, UiStrings> = {
  en: {read:"Read", back:"← Back to digest", search:"Fuzzy search title / author / tags…",
       nav:"EPICS Links", navOfficial:"Official", navLists:"Mailing lists", navCode:"Code & resources", navAbout:"About this site",
       disclaimer:"Summaries are AI-generated from the public EPICS Tech-talk archive; original messages © their authors. This is a community digest, not an official EPICS site.",
       chain:"Message chain", title:"EPICS Tech-talk Daily Digest", updated:"updated", topics:"topics", messages:"messages", total:"",
       originals:"originals linked per message", outcome:"Outcome: ", loading:"Loading…", empty:"No data yet.",
       noData:"No data yet: run the workflow once manually.",
       noAi:"AI summary unavailable; showing an excerpt of the original English mail.", mt:"machine translation", copyLink:"Copy link", copied:"Copied", shortcuts:"Shortcuts: / search · j/k move · u/d page · gg/G ends · m/o fold · Enter read · b theme · 1–7 language · Esc back", visits:"Visits", visitors:"Visitors", filterAll:"All", noResults:"No threads match.", statusOpen:"Open", statusAnswered:"Answered", statusAction:"Action required", statusAnnounced:"Announced", statusUnknown:"Unknown", newBadge:"NEW", newSince:"new since last visit", startedBy:"started", latestReply:"Latest reply", participants:"Participants", msgCount:"{n} messages", peopleCount:"{n} people", showAll:"Show all {n} messages", collapse:"Collapse", laterReply:"later", sortActivity:"Latest reply", sortNewest:"Newest topic", sortReplies:"Most replies", today:"Today", yesterday:"Yesterday", tagsLabel:"Tags", updatedToday:"Updated today", originalTruncated:"(truncated; full text in the archive)", showOriginal:"Original", hideOriginal:"Hide original", originalNote:"Original English text, quotes stripped", expandAll:"Expand all", foldAll:"Fold all", widthLabel:"Width", widthNarrow:"Narrow", widthMedium:"Medium", widthWide:"Wide"},
  zh: {read:"阅读", back:"← 返回简报", search:"模糊搜索标题 / 作者 / 标签…",
       nav:"EPICS 导航", navOfficial:"官方", navLists:"邮件列表", navCode:"源码与资源", navAbout:"关于本站",
       disclaimer:"摘要由 AI 根据公开的 EPICS Tech-talk 存档生成；邮件原文版权归作者所有。本站为社区简报，非 EPICS 官方站点。",
       chain:"邮件链", title:"EPICS Tech-talk 每日简报", updated:"更新", topics:"个主题", messages:"封邮件", total:"共",
       originals:"原文见每条链接", outcome:"结论：", loading:"加载中…", empty:"暂无数据。",
       noData:"还没有数据：先手动 Run workflow 跑一次。",
       noAi:"AI 摘要暂不可用，以下为英文原文摘录。", mt:"机翻", copyLink:"复制链接", copied:"已复制", shortcuts:"快捷键：/ 搜索 · j/k 移动 · u/d 翻页 · gg/G 首尾 · m/o 折叠 · Enter 阅读 · b 明暗 · 1–7 语言 · Esc 返回", visits:"访问", visitors:"访客", filterAll:"全部", noResults:"没有符合的主题。", statusOpen:"进行中", statusAnswered:"已答复", statusAction:"需行动", statusAnnounced:"公告", statusUnknown:"未知", newBadge:"新", newSince:"个上次访问后新增", startedBy:"首发", latestReply:"最新回复", participants:"参与者", msgCount:"{n} 封", peopleCount:"{n} 人", showAll:"展开全部 {n} 封", collapse:"收起", laterReply:"后回复", sortActivity:"最新回复", sortNewest:"最新主题", sortReplies:"回复最多", today:"今天", yesterday:"昨天", tagsLabel:"标签", updatedToday:"今日更新", originalTruncated:"（已截断，全文见存档）", showOriginal:"原文", hideOriginal:"收起原文", originalNote:"英文原文，已去引用", expandAll:"展开全部", foldAll:"折叠全部", widthLabel:"宽度", widthNarrow:"窄", widthMedium:"适中", widthWide:"宽"},
  ja: {read:"読む", back:"← 一覧に戻る", search:"タイトル / 著者 / タグをあいまい検索…",
       nav:"EPICS リンク", navOfficial:"公式", navLists:"メーリングリスト", navCode:"ソースと資料", navAbout:"このサイトについて",
       disclaimer:"要約は公開 EPICS Tech-talk アーカイブから AI が生成しています。原文の著作権は各著者に帰属します。本サイトはコミュニティによるダイジェストで、EPICS 公式サイトではありません。",
       chain:"メールチェーン", title:"EPICS Tech-talk デイリーダイジェスト", updated:"更新", topics:"件のトピック", messages:"件のメール", total:"全",
       originals:"原文は各リンク先", outcome:"結論：", loading:"読み込み中…", empty:"データがありません。",
       noData:"まだデータがありません：ワークフローを一度手動実行してください。",
       noAi:"AI 要約は利用できません。以下は英語原文の抜粋です。", mt:"機械翻訳", copyLink:"リンクをコピー", copied:"コピーしました", shortcuts:"ショートカット：/ 検索 · j/k 移動 · u/d ページ · gg/G 先頭/末尾 · m/o 折りたたみ · Enter 読む · b テーマ · 1–7 言語 · Esc 戻る", visits:"アクセス", visitors:"訪問者", filterAll:"すべて", noResults:"該当するトピックがありません。", statusOpen:"進行中", statusAnswered:"回答済み", statusAction:"要対応", statusAnnounced:"お知らせ", statusUnknown:"不明", newBadge:"新着", newSince:"件の新着（前回訪問以降）", startedBy:"投稿", latestReply:"最新の返信", participants:"参加者", msgCount:"{n} 件", peopleCount:"{n} 人", showAll:"全 {n} 件を表示", collapse:"折りたたむ", laterReply:"後に返信", sortActivity:"最新の返信", sortNewest:"新しいトピック", sortReplies:"返信が多い順", today:"今日", yesterday:"昨日", tagsLabel:"タグ", updatedToday:"本日更新", originalTruncated:"（省略あり。全文はアーカイブへ）", showOriginal:"原文", hideOriginal:"原文を閉じる", originalNote:"英語原文（引用除去済み）", expandAll:"すべて展開", foldAll:"すべて折りたたむ", widthLabel:"幅", widthNarrow:"狭い", widthMedium:"標準", widthWide:"広い"},
  ko: {read:"읽기", back:"← 목록으로", search:"제목 / 작성자 / 태그 퍼지 검색…",
       nav:"EPICS 링크", navOfficial:"공식", navLists:"메일링 리스트", navCode:"소스 및 자료", navAbout:"이 사이트 소개",
       disclaimer:"요약은 공개 EPICS Tech-talk 아카이브를 바탕으로 AI가 생성합니다. 원문 저작권은 각 작성자에게 있습니다. 이 사이트는 커뮤니티 다이제스트이며 EPICS 공식 사이트가 아닙니다.",
       chain:"메일 체인", title:"EPICS Tech-talk 일일 다이제스트", updated:"업데이트", topics:"개 주제", messages:"개 메일", total:"총",
       originals:"원문은 각 링크 참조", outcome:"결론: ", loading:"로딩 중…", empty:"데이터가 없습니다.",
       noData:"아직 데이터가 없습니다: 워크플로를 한 번 수동 실행하세요.",
       noAi:"AI 요약을 사용할 수 없어 영어 원문 발췌를 표시합니다.", mt:"기계 번역", copyLink:"링크 복사", copied:"복사됨", shortcuts:"단축키: / 검색 · j/k 이동 · u/d 페이지 · gg/G 처음/끝 · m/o 접기 · Enter 읽기 · b 테마 · 1–7 언어 · Esc 뒤로", visits:"방문", visitors:"방문자", filterAll:"전체", noResults:"일치하는 주제가 없습니다.", statusOpen:"진행 중", statusAnswered:"답변됨", statusAction:"조치 필요", statusAnnounced:"공지", statusUnknown:"알 수 없음", newBadge:"새 글", newSince:"개 새 글 (지난 방문 이후)", startedBy:"작성", latestReply:"최신 답장", participants:"참여자", msgCount:"{n}개", peopleCount:"{n}명", showAll:"전체 {n}개 보기", collapse:"접기", laterReply:"후 답장", sortActivity:"최신 답장", sortNewest:"새 주제", sortReplies:"답장 많은 순", today:"오늘", yesterday:"어제", tagsLabel:"태그", updatedToday:"오늘 업데이트", originalTruncated:"(잘림; 전체는 아카이브 참조)", showOriginal:"원문", hideOriginal:"원문 닫기", originalNote:"영어 원문, 인용 제거됨", expandAll:"모두 펼치기", foldAll:"모두 접기", widthLabel:"너비", widthNarrow:"좁게", widthMedium:"보통", widthWide:"넓게"},
  fr: {read:"Lire", back:"← Retour au résumé", search:"Recherche floue : titre / auteur / étiquettes…",
       nav:"Liens EPICS", navOfficial:"Officiel", navLists:"Listes de diffusion", navCode:"Code et ressources", navAbout:"À propos de ce site",
       disclaimer:"Les résumés sont générés par IA à partir des archives publiques EPICS Tech-talk ; les messages originaux appartiennent à leurs auteurs. Ceci est un résumé communautaire, pas un site officiel EPICS.",
       chain:"Chaîne de messages", title:"EPICS Tech-talk — Résumé quotidien", updated:"mis à jour le", topics:"sujets", messages:"messages", total:"",
       originals:"originaux liés à chaque message", outcome:"Conclusion : ", loading:"Chargement…", empty:"Aucune donnée.",
       noData:"Aucune donnée : lancez le workflow une fois manuellement.",
       noAi:"Résumé IA indisponible ; extrait du courriel original en anglais ci-dessous.", mt:"traduction automatique", copyLink:"Copier le lien", copied:"Copié", shortcuts:"Raccourcis : / recherche · j/k naviguer · u/d page · gg/G début/fin · m/o plier · Entrée lire · b thème · 1–7 langue · Échap retour", visits:"Visites", visitors:"Visiteurs", filterAll:"Tout", noResults:"Aucun sujet correspondant.", statusOpen:"Ouvert", statusAnswered:"Répondu", statusAction:"Action requise", statusAnnounced:"Annonce", statusUnknown:"Inconnu", newBadge:"Nouveau", newSince:"nouveaux depuis la dernière visite", startedBy:"premier message", latestReply:"Dernière réponse", participants:"Participants", msgCount:"{n} messages", peopleCount:"{n} personnes", showAll:"Tout afficher ({n})", collapse:"Réduire", laterReply:"plus tard", sortActivity:"Dernière réponse", sortNewest:"Sujets récents", sortReplies:"Plus de réponses", today:"Aujourd'hui", yesterday:"Hier", tagsLabel:"Étiquettes", updatedToday:"Mis à jour aujourd'hui", originalTruncated:"(tronqué ; texte complet dans l'archive)", showOriginal:"Original", hideOriginal:"Masquer l'original", originalNote:"Texte original en anglais, citations retirées", expandAll:"Tout déplier", foldAll:"Tout plier", widthLabel:"Largeur", widthNarrow:"Étroite", widthMedium:"Moyenne", widthWide:"Large"},
  de: {read:"Lesen", back:"← Zurück zur Übersicht", search:"Fuzzy-Suche: Titel / Autor / Tags…",
       nav:"EPICS-Links", navOfficial:"Offiziell", navLists:"Mailinglisten", navCode:"Code & Ressourcen", navAbout:"Über diese Seite",
       disclaimer:"Die Zusammenfassungen werden per KI aus dem öffentlichen EPICS-Tech-talk-Archiv erstellt; die Originalnachrichten gehören ihren Autoren. Dies ist ein Community-Digest, keine offizielle EPICS-Seite.",
       chain:"Nachrichtenverlauf", title:"EPICS Tech-talk Tagesdigest", updated:"aktualisiert", topics:"Themen", messages:"Nachrichten", total:"",
       originals:"Originale je Nachricht verlinkt", outcome:"Ergebnis: ", loading:"Laden…", empty:"Keine Daten.",
       noData:"Noch keine Daten: Workflow einmal manuell ausführen.",
       noAi:"KI-Zusammenfassung nicht verfügbar; unten ein Auszug aus der englischen Originalmail.", mt:"maschinelle Übersetzung", copyLink:"Link kopieren", copied:"Kopiert", shortcuts:"Tastatur: / Suche · j/k bewegen · u/d Seite · gg/G Anfang/Ende · m/o falten · Enter lesen · b Thema · 1–7 Sprache · Esc zurück", visits:"Aufrufe", visitors:"Besucher", filterAll:"Alle", noResults:"Keine passenden Themen.", statusOpen:"Offen", statusAnswered:"Beantwortet", statusAction:"Aktion nötig", statusAnnounced:"Ankündigung", statusUnknown:"Unbekannt", newBadge:"Neu", newSince:"neu seit letztem Besuch", startedBy:"gestartet", latestReply:"Letzte Antwort", participants:"Teilnehmer", msgCount:"{n} Nachrichten", peopleCount:"{n} Personen", showAll:"Alle {n} anzeigen", collapse:"Einklappen", laterReply:"später", sortActivity:"Letzte Antwort", sortNewest:"Neueste Themen", sortReplies:"Meiste Antworten", today:"Heute", yesterday:"Gestern", tagsLabel:"Tags", updatedToday:"Heute aktualisiert", originalTruncated:"(gekürzt; Volltext im Archiv)", showOriginal:"Original", hideOriginal:"Original ausblenden", originalNote:"Englischer Originaltext, Zitate entfernt", expandAll:"Alle ausklappen", foldAll:"Alle einklappen", widthLabel:"Breite", widthNarrow:"Schmal", widthMedium:"Mittel", widthWide:"Breit"},
  ru: {read:"Читать", back:"← Назад к дайджесту", search:"Нечёткий поиск: заголовок / автор / теги…",
       nav:"Ссылки EPICS", navOfficial:"Официально", navLists:"Списки рассылки", navCode:"Код и ресурсы", navAbout:"Об этом сайте",
       disclaimer:"Краткие содержания генерируются ИИ по открытому архиву EPICS Tech-talk; права на оригинальные сообщения принадлежат их авторам. Это сообщественный дайджест, а не официальный сайт EPICS.",
       chain:"Цепочка сообщений", title:"EPICS Tech-talk — ежедневный дайджест", updated:"обновлено", topics:"тем", messages:"сообщений", total:"всего ",
       originals:"оригиналы по ссылкам в сообщениях", outcome:"Итог: ", loading:"Загрузка…", empty:"Данных пока нет.",
       noData:"Данных пока нет: запустите workflow один раз вручную.",
       noAi:"Краткое содержание ИИ недоступно; ниже отрывок оригинального письма на английском.", mt:"машинный перевод", copyLink:"Копировать ссылку", copied:"Скопировано", shortcuts:"Клавиши: / поиск · j/k перемещение · u/d страница · gg/G начало/конец · m/o свернуть · Enter читать · b тема · 1–7 язык · Esc назад", visits:"Просмотры", visitors:"Посетители", filterAll:"Все", noResults:"Подходящих тем нет.", statusOpen:"Открыто", statusAnswered:"Отвечено", statusAction:"Требуется действие", statusAnnounced:"Анонс", statusUnknown:"Неизвестно", newBadge:"Новое", newSince:"новых с прошлого визита", startedBy:"первое сообщение", latestReply:"Последний ответ", participants:"Участники", msgCount:"{n} сообщений", peopleCount:"{n} чел.", showAll:"Показать все ({n})", collapse:"Свернуть", laterReply:"спустя", sortActivity:"Последний ответ", sortNewest:"Новые темы", sortReplies:"Больше ответов", today:"Сегодня", yesterday:"Вчера", tagsLabel:"Теги", updatedToday:"Обновлено сегодня", originalTruncated:"(обрезано; полный текст в архиве)", showOriginal:"Оригинал", hideOriginal:"Скрыть оригинал", originalNote:"Английский оригинал, цитаты удалены", expandAll:"Развернуть все", foldAll:"Свернуть все", widthLabel:"Ширина", widthNarrow:"Узкая", widthMedium:"Средняя", widthWide:"Широкая"},
};
