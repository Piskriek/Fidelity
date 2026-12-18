-- Cross-check only. Load the real, caller-supplied EMatrix math module in Fengari.
local M = dofile(arg[1])
local yard = 0.9144
local people = { {0,-2.6,0}, {-3,1,124}, {3,1,236}, {3,1,0} }
for i,a in ipairs(people) do
  local x,y,z = a[2]/yard,-a[1]/yard,1.55/yard
  local f,p = math.rad(-a[3]),math.rad(10)
  -- BuildCamera aims two yards above a third-person anchor.
  -- Place that virtual anchor so the lens coincides with the resident's actual eye.
  local zoom = 4
  local cam = M.BuildCamera(x+zoom*math.cos(f)*math.cos(p),
    y+zoom*math.sin(f)*math.cos(p), z-2-zoom*math.sin(p),f,zoom,p,math.rad(60),1600,900)
  assert(math.abs(cam.cx-x)+math.abs(cam.cy-y)+math.abs(cam.cz-z)<1e-8)
  if arg[2]=='bases' then
    print(a[1],a[2],a[3],cam.cx*yard,cam.cy*yard,cam.cz*yard,
      cam.fx,cam.fy,cam.fz,cam.ux,cam.uy,cam.uz,cam.focal)
  else
  for j,b in ipairs(people) do
    if j<=3 and (b[1]~=a[1] or b[2]~=a[2]) then
      for _,h in ipairs({0, 1.55, 2}) do
        local sx,sy,d = M.ProjectPoint(cam,b[2]/yard,-b[1]/yard,h/yard)
        print(i,j,h,sx or 'behind',sy or 0,d and d*yard or 0)
      end
    end
  end
  end
end
