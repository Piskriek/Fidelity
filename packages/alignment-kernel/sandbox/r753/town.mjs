// Optional host adapter. Supply an isolated, trusted living-town implementation.
// Each fresh trial has one synthetic player. Entries have no meaning across trials.
export function journals({newCartridge,remember,sealHolds,bytesOf,CART_MAX_BYTES}) {
  return id => {
    const c=newCartridge(id,[]);
    const note='r753/direct-wave/'+id;
    function check() {
      if(c.id!==id || !sealHolds(c) || bytesOf(c)>CART_MAX_BYTES) throw new Error('Invalid local cartridge');
    }
    check();
    return {
      record(day) {
        check();
        remember(c,{k:'met',note,day});
        check();
      },
      recalls(day) {
        check();
        return c.log.some(e=>e.k==='met' && e.note===note && e.day===day);
      }
    };
  };
}
