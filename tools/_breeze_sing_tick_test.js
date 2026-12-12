const fs = require('node:fs');
const plugin = require('./_breeze_sing_test.js');
const grant = JSON.parse(fs.readFileSync('E:\\AI\\WhaleGirl\\data\\plugins\\breeze-sing.flow-grant.json', 'utf8'));
const whale = {
  sendText: async (id, text) => { console.log('SEND_TEXT', id, JSON.stringify(text)); return { id: 'fake' }; },
  sendVoice: async (id, text) => { console.log('SEND_VOICE', id, JSON.stringify(text)); return { id: 'fake-voice' }; },
};
(async () => {
  const result = await plugin.hooks['timer.tick']({ whale, settings: grant.settings });
  console.log('TICK', JSON.stringify(result));
})();
