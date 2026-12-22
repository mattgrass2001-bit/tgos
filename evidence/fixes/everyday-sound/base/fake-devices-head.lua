-- Test harness (E-290): WirePlumber's own scripts/monitors/alsa.lua follows this part. Only the creation of the ALSA device is replaced by a null sink of the same name and priority, so its naming, its priorities and its rules are the real ones.
local RealNode = Node
Node = function (factory, p)
  local src = p["media.class"] == "Audio/Source"
  print (string.format ("NODE %-95s priority.session=%s", p["node.name"], p["priority.session"]))
  return RealNode ("adapter", { ["factory.name"]="support.null-audio-sink", ["node.name"]=p["node.name"], ["node.description"]=p["node.description"],
    ["media.class"]= p["media.class"]:find ("Internal") and p["media.class"] or src and "Audio/Source/Virtual" or "Audio/Sink", ["audio.position"]="FL,FR", ["priority.session"]=p["priority.session"], ["priority.driver"]=p["priority.driver"],
    ["object.linger"]=true })
end
