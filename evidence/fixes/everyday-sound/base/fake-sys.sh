#!/bin/bash
# Test harness (E-290): writes a made-up /sys at $1 with what TuneD and tgos-sound-awake read: a mainboard sound card with a Realtek chip and an Intel HDMI chip, and a graphics card with an AMD HDMI chip.
S=$1; P=$S/devices/pci0000:00
mkdir -p $S/module/snd_hda_intel/parameters $S/class/sound $S/bus/pci/{devices,drivers/snd_hda_intel} $S/bus/hdaudio/{devices,drivers} $S/devices/system/cpu
echo 1 >$S/module/snd_hda_intel/parameters/power_save; echo Y >$S/module/snd_hda_intel/parameters/power_save_controller
card(){ local d=$P/$2; mkdir -p $d/sound/card$1; echo "DEVTYPE=" >$d/uevent; printf 'DRIVER=snd_hda_intel\n' >$d/uevent; ln -sfn ../../../bus/pci/drivers/snd_hda_intel $d/driver; ln -sfn ../../../bus/pci $d/subsystem; ln -sfn ../../../devices/pci0000:00/$2 $S/bus/pci/devices/$2
 echo >$d/sound/card$1/uevent; ln -sfn ../../../../../class/sound $d/sound/card$1/subsystem; ln -sfn ../../../$2 $d/sound/card$1/device; ln -sfn ../../devices/pci0000:00/$2/sound/card$1 $S/class/sound/card$1; }
codec(){ local d=$P/$2/$1; mkdir -p $d/power $S/bus/hdaudio/drivers/$3; echo ${4:-auto} >$d/power/control; ln -sfn ../../../../bus/hdaudio/drivers/$3 $d/driver; ln -sfn ../../../devices/pci0000:00/$2/$1 $S/bus/hdaudio/devices/$1; }
card 0 0000:00:1f.3; card 1 0000:03:00.1
codec hdaudioC0D0 0000:00:1f.3 snd_hda_codec_alc882; codec hdaudioC0D2 0000:00:1f.3 snd_hda_codec_intelhdmi; codec hdaudioC1D0 0000:03:00.1 snd_hda_codec_atihdmi
