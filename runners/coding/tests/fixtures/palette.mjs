const field = key => document.getElementById(key);
const board = field('palette');
let stroke, swatches = [];
function updateList(){
  for(const tone of swatches)show(tone);
}
board.onpointerdown=event=>{
  stroke={};
  stroke.tone=event.choice;
  stroke.saved={...stroke.tone};
};
board.onpointermove=event=>{
  if(!stroke)return;
  if(stroke.tone){
    const patch=event.color;
    Object.assign(stroke.tone,patch);
    for(const i of ["hue","gain"])field("tone-"+i).value=patch[i].toFixed(2);
    refresh();return;
  }
};
board.onpointercancel=()=>{if(stroke?.tone){Object.assign(stroke.tone,stroke.saved);refresh();}stroke=undefined;};
board.onpointerup=()=>{stroke=undefined;};
