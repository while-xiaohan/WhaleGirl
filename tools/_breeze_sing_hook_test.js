const fs = require('node:fs');
const path = require('node:path');
const plugin = require('./_breeze_sing_test.js');

const grant = JSON.parse(fs.readFileSync('E:\\AI\\WhaleGirl\\data\\plugins\\breeze-sing.flow-grant.json', 'utf8'));
const chatId = 'test-online-' + Date.now();
const whale = {
  sendText: async (id, text, options) => {
    console.log('SEND_TEXT', id, JSON.stringify(text), options && options.chatType);
    return { id: 'fake-' + Date.now() };
  },
  sendVoice: async (id, text, options) => {
    console.log('SEND_VOICE', id, JSON.stringify(text), options && options.chatType);
    return { id: 'fake-voice-' + Date.now() };
  },
};

(async () => {
  const message = {
    text: '翻唱 偏爱',
    chatId,
    senderId: chatId,
    senderName: '自动找源测试',
    chatType: 'private',
    msgId: 'test-msg-' + Date.now(),
  };
  const result = await plugin.hooks['chat.pre_reply']({ whale, message, settings: grant.settings });
  console.log('HOOK_RESULT', JSON.stringify(result));
})();
