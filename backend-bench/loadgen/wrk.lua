-- MODE=get|post|item selects the request; results are printed as one JSON line.
local mode = os.getenv("MODE") or "get"

if mode == "post" then
  wrk.method = "POST"
  wrk.headers["Content-Type"] = "application/json"
  wrk.body = '{"name":"bench","price":1234}'
elseif mode == "item" then
  function request()
    return wrk.format("GET", "/items/" .. math.random(1, 10000))
  end
end

function done(s, latency, requests)
  local e = s.errors
  io.write(string.format(
    'RESULT {"requests":%d,"seconds":%.3f,"p50_ms":%.3f,"p99_ms":%.3f,"socket_errors":%d,"bad_status":%d}\n',
    s.requests, s.duration / 1e6, latency:percentile(50) / 1000, latency:percentile(99) / 1000,
    e.connect + e.read + e.write + e.timeout, e.status))
end
