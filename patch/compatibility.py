def compare_desk_profiles(required, current):
    differences = []
    if required.desk_type != current.desk_type:
        differences.append(f'需要台面类型 {required.desk_type}')
    available = current.by_code
    for source in required.channels:
        destination = available.get(source.code)
        if destination is None:
            differences.append(f'缺少灯道 {source.code}')
            continue
        if source.role != destination.role:
            differences.append(f'灯道 {source.code} 的角色不符')
        source_range = (source.calibration.low, source.calibration.high)
        destination_range = (destination.calibration.low, destination.calibration.high)
        if source_range != destination_range:
            differences.append(f'灯道 {source.code} 的标定范围不符')
    return tuple(differences)
