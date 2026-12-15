'use strict';

/**
 * 聊天里的朋友圈手动互动指令解析。
 *
 * 只做一件事：把「给 yy. 的朋友圈点个赞」这种话解析成一份互动参数，
 * 不碰微信、不产生任何副作用。真正执行在 Bot.runMomentsCommand()，
 * 最终由桥接的 moments_actions.perform() 点下去。
 *
 * 为什么单独一个文件：这批改动要能打成 patch 移植到下一版鲸鲸。
 * 新文件不会和上游改动冲突，chat.js 里只需要一个 import 和一处调用，
 * 升级后重新应用补丁时不用在几千行里手抄代码。
 *
 * 设计边界：
 * - 只认祈使句。「我刚刚给她朋友圈点赞了」这类叙述不能触发，否则聊天里
 *   一提到点赞就真去点，容易误操作。
 * - 不确定就返回 null，交给模型正常聊天；宁可漏触发，也不乱点。
 */

// 人称代词不当发布者：说「给我点赞」多半是开玩笑，不是让鲸鲸赞自己的朋友圈。
// 另外朋友圈里自己的动态本来也不该点赞。
const NOT_A_PERSON = new Set([
  '我', '你', '她', '他', '它', '自己', '我们', '你们', '她们', '他们',
  '人家', '俺', '咱', '咱们', 'ta', 'TA', 'Ta', 'tA', '对方', '别人',
]);

// 这些词说明指的是「某条消息 / 这段时间」，不是某个具体的人。
const NOT_A_TARGET = /(朋友圈|动态|这条|那条|这条消息|聊天记录|聊天|群里|上面|下面|刚才|刚刚|之前|全部|所有|大家|每个人)/;

// 名字里带这些字说明是疑问句或否定句（「会不会给…点赞」「为什么不给…点赞」），不当指令。
const QUESTIONISH = /[不没会要想能什为吗呢]/;

// 句尾的语气词：只放行祈使语气，不要「了 / 啦 / 过」——那些通常是已经做过的事。
const TAIL_WORDS = ['吧', '呗', '呀', '啊', '哈', '嘛', '哦', '喔', '噢', '吗', '呀啊'];

// 句首的客气话和介词，可以叠加（「麻烦你帮我给」）。
const LEAD_WORDS = [
  '麻烦你', '麻烦', '能不能', '可不可以', '可以', '帮我', '帮忙', '给我', '替我',
  '请', '你', '把', '朋友圈里', '朋友圈上', '朋友圈', '去给', '去帮', '去', '给', '帮', '能', '里', '上',
];

const LIKE_RE = /(点个?赞|点一下赞|点个赞|赞一个|赞一下|点赞)/;
const COMMENT_RE = /(评论|留言)/;

// 评论内容前面常带的量词/冒号，去掉才是真正要说的话。
const COMMENT_LEAD_RE = /^(?:一下|一句|一个|一声|个|句|声)?\s*[：:，,]?\s*/;
const COMMENT_QUOTES = /^["'“”‘’「」『』\s]+|["'“”‘’「」『』\s]+$/g;

function cleanTail(text) {
  let s = String(text == null ? '' : text).trim();
  // 末尾标点先去掉，方便判断语气词。
  s = s.replace(/[\s。！!？?~～…、]+$/u, '');
  for (let i = 0; i < 3; i += 1) {
    const before = s;
    for (const word of TAIL_WORDS) {
      if (s.length > word.length && s.endsWith(word)) { s = s.slice(0, -word.length); break; }
    }
    if (s === before) break;
  }
  return s.trim();
}

function stripLead(text) {
  let s = String(text || '').trim();
  for (let round = 0; round < 8; round += 1) {
    const before = s;
    for (const word of LEAD_WORDS) {
      if (s.startsWith(word)) { s = s.slice(word.length).trim(); break; }
    }
    if (s === before) break;
  }
  // 「yy.的朋友圈」剥到这里已经只剩「yy.的」。
  return s.replace(/的$/u, '').replace(/朋友圈$/u, '').replace(/的$/u, '').trim();
}

function validName(name) {
  if (!name) return false;
  if (name.length > 20) return false;
  if (NOT_A_PERSON.has(name)) return false;
  if (NOT_A_TARGET.test(name)) return false;
  if (QUESTIONISH.test(name)) return false;
  // 纯符号（比如用户只打了「。」）不算名字。
  return /[\p{L}\p{N}]/u.test(name);
}

/**
 * 解析一句聊天消息，命中朋友圈互动时返回参数，否则返回 null。
 *
 * @param {string} text 原始消息正文
 * @returns {null|{action:'like'|'comment', publisher:string, content?:string}}
 */
function parseMomentsCommand(text) {
  const raw = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
  if (!raw || raw.length > 60) return null;
  const s = cleanTail(raw);
  if (!s) return null;

  // 评论优先判断：「评论」比「点赞」更具体，一句话里两者都有时按评论理解。
  const isComment = COMMENT_RE.test(s) && s.includes('朋友圈');
  const verbRe = isComment ? COMMENT_RE : LIKE_RE;
  const hit = s.match(verbRe);
  if (!hit) return null;
  // 动词必须在句子后半段：开头就说「点赞」的（「点赞这条朋友圈」）指向不明，交给模型。
  if (hit.index < 1) return null;

  const head = s.slice(0, hit.index);
  const publisher = stripLead(head);
  if (!validName(publisher)) return null;

  if (!isComment) {
    // 点赞句尾除了动词不该再拖东西：「给 yy. 点赞收到了」这种不是指令。
    const tail = s.slice(hit.index + hit[0].length).trim();
    if (tail) return null;
    return { action: 'like', publisher };
  }

  const rest = s.slice(hit.index + hit[0].length)
    .replace(COMMENT_LEAD_RE, '')
    .replace(COMMENT_QUOTES, '')
    .trim();
  if (!rest || rest.length > 200) return null;
  return { action: 'comment', publisher, content: rest };
}

module.exports = { parseMomentsCommand };