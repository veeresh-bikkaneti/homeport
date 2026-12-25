// Event bus: the only link from core to the screen. Core emits; the shell listens.
// Layer: core. Allowed imports: core only.

const listeners=[];const emit=m=>listeners.forEach(f=>f(m));
// render() asks the shell to redraw every component; components never call each other.
const onRender=[];function render(){onRender.forEach(f=>f())}
export {listeners,emit,onRender,render};
