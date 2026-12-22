-- Test harness (E-290): made-up sound devices, given to the createNode of the alsa.lua above with the properties that the names and priorities are built from.
device_names_table = {}; node_names_table = {}; id_name_table = {}
local n = 0
KEPT = {}                                       -- as a real device does: an object that nobody holds would be removed
local function dev (name, bus, nodes)
  n = n + 1
  local n = n
  local parent = { properties = { ["spa.object.id"]=tostring(n), ["device.name"]="alsa_card."..name, ["device.bus"]=bus, ["device.nick"]=name, ["device.description"]=name, ["api.alsa.use-acp"]="true" }, ["bound-id"]=n,
    store_managed_object=function(_, id, object) KEPT[n * 1000 + id] = object end, set_managed_pending=function() end }
  id_name_table[n] = {}
  for i, x in ipairs (nodes) do
    createNode (parent, i, "Node", "api.alsa.acp."..x[1], { ["api.alsa.pcm.stream"]=x[2], ["alsa.device"]=x[3], ["device.profile.name"]=x[4], ["device.profile.description"]=x[4], ["alsa.name"]=x[4], ["object.path"]="x",
      ["api.alsa.path"]=x[5], ["api.alsa.split.position"]=x[5] and x[6], ["api.alsa.split.hw-position"]=x[5] and x[7] })
  end
end
DEVS = {
  board = function () dev ("pci-0000_00_1f.3", "pci", { {"sink","playback","0","analog-stereo"}, {"source","capture","0","analog-stereo"} }) end,
  hdmi = function () dev ("pci-0000_03_00.1", "pci", { {"sink","playback","3","hdmi-stereo"} }) end,
  hdmi_last = function () dev ("pci-0000_03_00.1", "pci", { {"sink","playback","11","hdmi-stereo-extra4"} }) end,
  -- as the base's ALSA profile makes it (alsa/ucm2/USB-Audio/Sony/DualSense-PS5-HiFi.conf, SplitPCM): two outputs that share one hidden device, and a microphone
  dualsense_split = function () dev ("usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00", "usb", {
    {"sink","playback","0","HiFi: Speaker: sink","hw:Controller","[ MONO ]","[ AUX0, AUX1, AUX2, AUX3 ]"}, {"sink","playback","0","HiFi: Headphones: sink","hw:Controller","[ FL, FR ]","[ AUX0, AUX1, AUX2, AUX3 ]"},
    {"source","capture","0","HiFi: Mic: source","hw:Controller","[ MONO ]","[ AUX0, AUX1 ]"} }) end,
  dualsense = function () dev ("usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00", "usb", { {"sink","playback","0","HiFi: Speaker: sink"}, {"source","capture","0","HiFi: Mic: source"} }) end,
  edge = function () dev ("usb-Sony_Interactive_Entertainment_DualSense_Edge_Wireless_Controller-00", "usb", { {"sink","playback","0","analog-surround-40"} }) end,
  ds4 = function () dev ("usb-Sony_Computer_Entertainment_Wireless_Controller-00", "usb", { {"sink","playback","0","analog-stereo"}, {"source","capture","0","mono-fallback"} }) end,
  ds4dongle = function () dev ("usb-Sony_Interactive_Entertainment_DUALSHOCK_R_4_USB_Wireless_Adaptor-00", "usb", { {"sink","playback","0","analog-stereo"} }) end,
  inzone = function () dev ("usb-Sony_INZONE_H9-00", "usb", { {"sink","playback","0","HiFi: Headphones: sink"} }) end,
  headset = function () dev ("usb-HyperX_Cloud_II_Wireless-00", "usb", { {"sink","playback","0","analog-stereo"}, {"source","capture","0","mono-fallback"} }) end,
}
for w in (Conf.get_section_as_properties ("tgos.test")["devices"]):gmatch ("%S+") do DEVS[w] () end
