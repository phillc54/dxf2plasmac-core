# dxf2plasmac-core
Core files for a basic converter from dxf to gcode.

There are two python libraries required, ezdxf and shapely, these can be installed as follows:

    pip3 install ezdxf==1.4.0 --break-system-packages
    pip3 install shapely==2.0.7 --break-system-packages --no-deps

These version are not the latest but are used to keep compatibility with Debian Bookworm.

If you are using Debian Trixie then you could use the versions that install via apt but you will not be able to share saved projects with a Bookworm installation.

    sudo apt install python3-ezdxf
    sudo apt install python3-shapely

## adding as subtree in lieu of existing directory
Back up any uncommitted or local-only changes.

Remove the existing folder from Git and commit the deletion:

    git rm -rf dxf2plasmac
    git commit -m "prepare for split"

Add the remote:

    git remote add -f sub-remote https://github.com/phillc54/dxf2plasmac-core.git

Add the subtree in the previous location:

    git subtree add --prefix=dxf2plasmac https://github.com/phillc54/dxf2plasmac-core.git main --squash

## pushing and pulling core in a subtree
Pull updates:

    git subtree pull --prefix=dxf2plasmac sub-remote main --squash
    
Push edits upstream:

    git subtree push --prefix=dxf2plasmac sub-remote main
