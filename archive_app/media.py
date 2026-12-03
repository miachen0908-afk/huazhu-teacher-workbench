import json
import shutil
import struct
import subprocess


KINDS = {**dict.fromkeys(('.mp4', '.m4v', '.mov', '.webm', '.mkv', '.avi'), '视频'), '.pdf': 'PDF',
         '.doc': 'Word', '.docx': 'Word', **dict.fromkeys(('.jpg', '.jpeg', '.png', '.webp'), '图片'),
         '.xlsx': '表格', '.xls': '表格', '.txt': '文本', '.csv': '表格', '.zip': '其他', '.rar': '其他'}


def atoms(stream, start, end):
    while start + 8 <= end:
        stream.seek(start)
        size, name = struct.unpack('>I4s', stream.read(8))
        header = 8
        if size == 1:
            size = struct.unpack('>Q', stream.read(8))[0]
            header = 16
        if size == 0:
            size = end - start
        if size < header or start + size > end:
            break
        yield name, start + header, start + size
        start += size


def content(stream, positions, limit=128):
    if not positions:
        return b''
    start, end = positions
    stream.seek(start)
    return stream.read(min(end - start, limit))


def mp4_metadata(path):
    with path.open('rb') as stream:
        moov = next(((start, end) for name, start, end in atoms(stream, 0, path.stat().st_size) if name == b'moov'), None)
        if not moov:
            return {}
        duration = None
        width = height = None
        for name, start, end in atoms(stream, *moov):
            if name == b'mvhd':
                data = content(stream, (start, end))
                timescale, length = struct.unpack_from('>IQ' if data[0] else '>II', data, 20 if data[0] else 12)
                duration = round(length / timescale, 2) if timescale else None
            if name != b'trak' or width is not None:
                continue
            track = {key: (first, last) for key, first, last in atoms(stream, start, end)}
            if b'mdia' not in track:
                continue
            handler = next(((first, last) for key, first, last in atoms(stream, *track[b'mdia']) if key == b'hdlr'), None)
            if content(stream, handler)[8:12] != b'vide':
                continue
            header = content(stream, track.get(b'tkhd'))
            if not header:
                continue
            offset = 52 if header[0] else 40
            a, b = struct.unpack_from('>ii', header, offset)
            width, height = (round(value / 65536) for value in struct.unpack_from('>II', header, offset + 36))
            if abs(b) > abs(a):
                width, height = height, width
        return {'duration': duration, 'width': width, 'height': height}


def video_metadata(path):
    probe = shutil.which('ffprobe')
    try:
        if probe:
            result = subprocess.run([probe, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                     'stream=width,height:stream_side_data=rotation:format=duration', '-of', 'json', str(path)],
                                    capture_output=True, check=True, timeout=15)
            data = json.loads(result.stdout)
            track = data.get('streams', [{}])[0]
            width, height = track.get('width'), track.get('height')
            rotation = next((item['rotation'] for item in track.get('side_data_list', []) if 'rotation' in item), 0)
            if rotation % 180:
                width, height = height, width
            duration = data.get('format', {}).get('duration')
            return {'width': width, 'height': height, 'duration': float(duration) if duration else None}
        if path.suffix.lower() in ('.mov', '.mp4', '.m4v'):
            return mp4_metadata(path)
    except (OSError, ValueError, subprocess.SubprocessError, struct.error, IndexError):
        pass
    return {}
