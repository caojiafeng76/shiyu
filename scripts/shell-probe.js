// CI only. Exercise the installed extension with a private session and empty settings.
import Fanyi from './production.js';

export default class ShellProbe extends Fanyi {
    enable() {
        super.enable();
        console.log("Fanyi extension enabled");
    }

    _update(data) {
        console.log("Fanyi update", data.kind);
        super._update(data);
        if (data.kind === 'settings' && this._bound) {
            this._call('translate', 'Test selection');
        } else if (data.kind === 'error' && this._box && this._status.text.includes('DeepSeek')) {
            const id = data.id;
            super._update({kind: 'result', id, result: '测试选区'});
            super._update({kind: 'speech', id, side: 'source'});
            if (this._timer || this._result.text !== '测试选区')
                throw Error('Invalid playback or translation state');
            super._update({kind: 'speech', id, side: null});
            if (!this._timer)
                throw Error('Auto-close did not resume');
            this._close();
            console.log('FANYI_SHELL_OK');
        }
    }
}
