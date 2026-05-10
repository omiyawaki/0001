import Foundation

public enum DistanceUnits {
    public static let metersPerMile = 1609.344
    public static let metersPerFoot = 0.3048
}

public struct TrackIconPoint: Codable, Hashable, Sendable {
    public let x: Double
    public let y: Double

    public init(x: Double, y: Double) {
        self.x = x
        self.y = y
    }
}

public struct Milestone: Codable, Hashable, Identifiable, Sendable {
    public let id: String
    public let label: String
    public let meters: Double
    public let colorHex: Int

    public init(id: String, label: String, meters: Double, colorHex: Int) {
        self.id = id
        self.label = label
        self.meters = meters
        self.colorHex = colorHex
    }

    public func exactLaps(for track: Track) -> Double {
        meters / track.lapLengthMeters
    }

    public func firstWholeLapAtOrOver(for track: Track) -> Int {
        Int(ceil(exactLaps(for: track)))
    }

    public var exactLaps: Double {
        exactLaps(for: TrackCatalog.defaultTrack)
    }

    public var firstWholeLapAtOrOver: Int {
        firstWholeLapAtOrOver(for: TrackCatalog.defaultTrack)
    }
}

public struct Track: Codable, Hashable, Identifiable, Sendable {
    public let id: String
    public let name: String
    public let location: String
    public let sourceDescription: String
    public let lapLengthMeters: Double
    public let lapElevationGainMeters: Double
    public let lapElevationLossMeters: Double
    public let elevationSourceDescription: String?
    public let thumbnailResourceName: String?
    public let milestones: [Milestone]
    public let iconPoints: [TrackIconPoint]

    public init(
        id: String,
        name: String,
        location: String,
        sourceDescription: String,
        lapLengthMeters: Double,
        lapElevationGainMeters: Double = 0,
        lapElevationLossMeters: Double = 0,
        elevationSourceDescription: String? = nil,
        thumbnailResourceName: String? = nil,
        milestones: [Milestone],
        iconPoints: [TrackIconPoint] = []
    ) {
        self.id = id
        self.name = name
        self.location = location
        self.sourceDescription = sourceDescription
        self.lapLengthMeters = lapLengthMeters
        self.lapElevationGainMeters = lapElevationGainMeters
        self.lapElevationLossMeters = lapElevationLossMeters
        self.elevationSourceDescription = elevationSourceDescription
        self.thumbnailResourceName = thumbnailResourceName
        self.milestones = milestones
        self.iconPoints = iconPoints
    }

    public func distanceMeters(forLaps laps: Double) -> Double {
        max(0, laps) * lapLengthMeters
    }

    public func distanceKilometers(forLaps laps: Double) -> Double {
        distanceMeters(forLaps: laps) / 1_000
    }

    public func distanceMiles(forLaps laps: Double) -> Double {
        distanceMeters(forLaps: laps) / DistanceUnits.metersPerMile
    }

    public func distanceFeet(forLaps laps: Double) -> Double {
        distanceMeters(forLaps: laps) / DistanceUnits.metersPerFoot
    }

    public func elevationGainMeters(forLaps laps: Double) -> Double {
        max(0, laps) * lapElevationGainMeters
    }

    public func elevationGainFeet(forLaps laps: Double) -> Double {
        elevationGainMeters(forLaps: laps) / DistanceUnits.metersPerFoot
    }

    public func elevationLossMeters(forLaps laps: Double) -> Double {
        max(0, laps) * lapElevationLossMeters
    }

    public func elevationLossFeet(forLaps laps: Double) -> Double {
        elevationLossMeters(forLaps: laps) / DistanceUnits.metersPerFoot
    }

    public func paceSecondsPerMile(laps: Double, elapsedSeconds: Double?) -> Double? {
        guard let elapsedSeconds, elapsedSeconds > 0 else {
            return nil
        }
        let miles = distanceMiles(forLaps: laps)
        guard miles > 0 else {
            return nil
        }
        return elapsedSeconds / miles
    }

    public func highestMilestone(forMeters meters: Double) -> Milestone? {
        milestones.last { meters >= $0.meters }
    }

    public var lapLengthMiles: Double {
        lapLengthMeters / DistanceUnits.metersPerMile
    }

    public var standardTrackLaneNumber: Int? {
        let prefix = "standard_track_lane_"
        guard id.hasPrefix(prefix) else {
            return nil
        }
        return Int(id.dropFirst(prefix.count))
    }

    public var shortCode: String {
        if let standardTrackLaneNumber {
            return "S\(standardTrackLaneNumber)"
        }

        let initials = name
            .split { !$0.isLetter && !$0.isNumber }
            .prefix(3)
            .compactMap(\.first)
            .map { String($0).uppercased() }
            .joined()

        if initials.count >= 2 {
            return String(initials.prefix(3))
        }

        let compactName = name
            .filter { $0.isLetter || $0.isNumber }
            .uppercased()
        return String(compactName.prefix(3))
    }
}

public enum TrackCatalog {
    public static let defaultTrackID = "albany_greenway_1m"

    public static let defaultMilestones: [Milestone] = [
        Milestone(id: "five_k", label: "5K", meters: 5_000, colorHex: 0x2E7D32),
        Milestone(id: "ten_k", label: "10K", meters: 10_000, colorHex: 0x1565C0),
        Milestone(id: "half_marathon", label: "Half", meters: 21_097.5, colorHex: 0xEF6C00),
        Milestone(id: "marathon", label: "Marathon", meters: 42_195, colorHex: 0xC62828)
    ]

    private static let standardTrackLaneStaggersMeters: [Int: Double] = [
        1: 0.000,
        2: 7.038,
        3: 14.704,
        4: 22.370,
        5: 30.034,
        6: 37.700
    ]

    public static let tracks: [Track] = [
        Track(
            id: defaultTrackID,
            name: "Albany Greenway",
            location: "Greenway N/S, Albany",
            sourceDescription: "Visual curb, 1 m offset",
            lapLengthMeters: 335.85850188224555,
            lapElevationGainMeters: 2.6834690714556757,
            lapElevationLossMeters: 2.6834690714556757,
            elevationSourceDescription: "FEMA 2019 DEM",
            thumbnailResourceName: "albany-greenway-1m",
            milestones: defaultMilestones,
            iconPoints: [
                TrackIconPoint(x: 0.92208, y: 0.91402),
                TrackIconPoint(x: 0.88967, y: 0.91458),
                TrackIconPoint(x: 0.85772, y: 0.90179),
                TrackIconPoint(x: 0.82849, y: 0.88045),
                TrackIconPoint(x: 0.80735, y: 0.86282),
                TrackIconPoint(x: 0.78306, y: 0.84208),
                TrackIconPoint(x: 0.76693, y: 0.82798),
                TrackIconPoint(x: 0.74621, y: 0.81016),
                TrackIconPoint(x: 0.72505, y: 0.79228),
                TrackIconPoint(x: 0.70013, y: 0.77149),
                TrackIconPoint(x: 0.68121, y: 0.75600),
                TrackIconPoint(x: 0.66319, y: 0.74195),
                TrackIconPoint(x: 0.64466, y: 0.72842),
                TrackIconPoint(x: 0.62705, y: 0.71643),
                TrackIconPoint(x: 0.60631, y: 0.70334),
                TrackIconPoint(x: 0.58793, y: 0.69259),
                TrackIconPoint(x: 0.56921, y: 0.68244),
                TrackIconPoint(x: 0.55016, y: 0.67295),
                TrackIconPoint(x: 0.53070, y: 0.66414),
                TrackIconPoint(x: 0.51097, y: 0.65611),
                TrackIconPoint(x: 0.49089, y: 0.64888),
                TrackIconPoint(x: 0.47057, y: 0.64247),
                TrackIconPoint(x: 0.45006, y: 0.63682),
                TrackIconPoint(x: 0.42941, y: 0.63180),
                TrackIconPoint(x: 0.40715, y: 0.62693),
                TrackIconPoint(x: 0.38008, y: 0.62149),
                TrackIconPoint(x: 0.34354, y: 0.61444),
                TrackIconPoint(x: 0.30728, y: 0.60697),
                TrackIconPoint(x: 0.27162, y: 0.59800),
                TrackIconPoint(x: 0.23711, y: 0.58624),
                TrackIconPoint(x: 0.20467, y: 0.57037),
                TrackIconPoint(x: 0.18229, y: 0.55702),
                TrackIconPoint(x: 0.15242, y: 0.53667),
                TrackIconPoint(x: 0.12475, y: 0.51443),
                TrackIconPoint(x: 0.10437, y: 0.49820),
                TrackIconPoint(x: 0.08612, y: 0.48456),
                TrackIconPoint(x: 0.06595, y: 0.46832),
                TrackIconPoint(x: 0.04304, y: 0.45089),
                TrackIconPoint(x: 0.02419, y: 0.43559),
                TrackIconPoint(x: 0.00502, y: 0.40778),
                TrackIconPoint(x: 0.00000, y: 0.37861),
                TrackIconPoint(x: 0.00626, y: 0.35143),
                TrackIconPoint(x: 0.02574, y: 0.32099),
                TrackIconPoint(x: 0.04403, y: 0.29637),
                TrackIconPoint(x: 0.06707, y: 0.26732),
                TrackIconPoint(x: 0.08030, y: 0.25044),
                TrackIconPoint(x: 0.09978, y: 0.22488),
                TrackIconPoint(x: 0.11385, y: 0.20693),
                TrackIconPoint(x: 0.13468, y: 0.17990),
                TrackIconPoint(x: 0.15725, y: 0.15022),
                TrackIconPoint(x: 0.17721, y: 0.12484),
                TrackIconPoint(x: 0.19757, y: 0.10106),
                TrackIconPoint(x: 0.21628, y: 0.08941),
                TrackIconPoint(x: 0.24313, y: 0.08542),
                TrackIconPoint(x: 0.27500, y: 0.09424),
                TrackIconPoint(x: 0.29784, y: 0.10916),
                TrackIconPoint(x: 0.31977, y: 0.12254),
                TrackIconPoint(x: 0.34101, y: 0.13751),
                TrackIconPoint(x: 0.36269, y: 0.15427),
                TrackIconPoint(x: 0.39046, y: 0.17381),
                TrackIconPoint(x: 0.42019, y: 0.19589),
                TrackIconPoint(x: 0.44690, y: 0.21680),
                TrackIconPoint(x: 0.46248, y: 0.22876),
                TrackIconPoint(x: 0.49064, y: 0.25041),
                TrackIconPoint(x: 0.52012, y: 0.27315),
                TrackIconPoint(x: 0.54941, y: 0.29610),
                TrackIconPoint(x: 0.57105, y: 0.31321),
                TrackIconPoint(x: 0.59512, y: 0.33233),
                TrackIconPoint(x: 0.61330, y: 0.34471),
                TrackIconPoint(x: 0.63490, y: 0.36249),
                TrackIconPoint(x: 0.65340, y: 0.37646),
                TrackIconPoint(x: 0.67671, y: 0.39378),
                TrackIconPoint(x: 0.69581, y: 0.40885),
                TrackIconPoint(x: 0.72018, y: 0.42739),
                TrackIconPoint(x: 0.74847, y: 0.45105),
                TrackIconPoint(x: 0.76346, y: 0.46397),
                TrackIconPoint(x: 0.78564, y: 0.48255),
                TrackIconPoint(x: 0.80551, y: 0.49898),
                TrackIconPoint(x: 0.82301, y: 0.51437),
                TrackIconPoint(x: 0.84209, y: 0.53282),
                TrackIconPoint(x: 0.85834, y: 0.54850),
                TrackIconPoint(x: 0.88028, y: 0.56875),
                TrackIconPoint(x: 0.89446, y: 0.58324),
                TrackIconPoint(x: 0.92061, y: 0.60922),
                TrackIconPoint(x: 0.93820, y: 0.62847),
                TrackIconPoint(x: 0.95726, y: 0.64803),
                TrackIconPoint(x: 0.97639, y: 0.67447),
                TrackIconPoint(x: 0.98732, y: 0.69464),
                TrackIconPoint(x: 0.99586, y: 0.72241),
                TrackIconPoint(x: 0.99967, y: 0.75892),
                TrackIconPoint(x: 1.00000, y: 0.79482),
                TrackIconPoint(x: 0.99507, y: 0.82163),
                TrackIconPoint(x: 0.98725, y: 0.84801),
                TrackIconPoint(x: 0.97394, y: 0.87597),
                TrackIconPoint(x: 0.95283, y: 0.89894),
                TrackIconPoint(x: 0.92208, y: 0.91402)
            ]
        )
    ] + trailLoopTracks + standardTrackTracks

    public static var defaultTrack: Track {
        tracks[0]
    }

    public static func track(for id: String) -> Track? {
        tracks.first { $0.id == id }
    }

    private static var standardTrackTracks: [Track] {
        standardTrackLaneStaggersMeters.keys.sorted().map { lane in
            let length = 400.0 + (standardTrackLaneStaggersMeters[lane] ?? 0)
            return Track(
                id: "standard_track_lane_\(lane)",
                name: "Standard Track Lane \(lane)",
                location: "400 m standard track",
                sourceDescription: "World Athletics standard track",
                lapLengthMeters: length,
                lapElevationGainMeters: 0,
                lapElevationLossMeters: 0,
                elevationSourceDescription: "Assumed flat",
                milestones: defaultMilestones,
                iconPoints: standardTrackIconPoints(lane: lane)
            )
        }
    }

    private static func standardTrackRadiusMeters(lane: Int) -> Double {
        let staggerMeters = standardTrackLaneStaggersMeters[lane] ?? 0
        return 36.800 + staggerMeters / (2.0 * Double.pi)
    }

    private static func standardTrackIconPoints(lane: Int) -> [TrackIconPoint] {
        let halfStraightMeters = 84.390 / 2.0
        let radiusMeters = standardTrackRadiusMeters(lane: lane)
        let maxRadiusMeters = standardTrackLaneStaggersMeters.keys
            .map { standardTrackRadiusMeters(lane: $0) }
            .max() ?? radiusMeters
        let boundsSide = (halfStraightMeters + maxRadiusMeters) * 2.0
        let stepsPerHalfCircle = 24
        var coordinates: [(x: Double, y: Double)] = []

        coordinates.append((x: -halfStraightMeters, y: -radiusMeters))
        coordinates.append((x: halfStraightMeters, y: -radiusMeters))
        for step in 1...stepsPerHalfCircle {
            let angle = -Double.pi / 2.0 + Double(step) / Double(stepsPerHalfCircle) * Double.pi
            coordinates.append((
                x: halfStraightMeters + radiusMeters * cos(angle),
                y: radiusMeters * sin(angle)
            ))
        }
        coordinates.append((x: -halfStraightMeters, y: radiusMeters))
        for step in 1...stepsPerHalfCircle {
            let angle = Double.pi / 2.0 + Double(step) / Double(stepsPerHalfCircle) * Double.pi
            coordinates.append((
                x: -halfStraightMeters + radiusMeters * cos(angle),
                y: radiusMeters * sin(angle)
            ))
        }

        return coordinates.map { coordinate in
            TrackIconPoint(
                x: 0.5 + coordinate.x / boundsSide,
                y: 0.5 + coordinate.y / boundsSide
            )
        }
    }
}

public struct RunEntry: Codable, Equatable, Identifiable, Sendable {
    public var id: UUID
    public var trackID: String
    public var date: Date
    public var laps: Double
    public var elapsedSeconds: Double?
    public var lapStart: Date?
    public var lapEnd: Date?
    public var source: String?
    public var note: String
    public var createdAt: Date
    public var updatedAt: Date

    public init(
        id: UUID = UUID(),
        trackID: String = TrackCatalog.defaultTrackID,
        date: Date,
        laps: Double,
        elapsedSeconds: Double? = nil,
        lapStart: Date? = nil,
        lapEnd: Date? = nil,
        source: String? = nil,
        note: String = "",
        createdAt: Date = Date(),
        updatedAt: Date = Date()
    ) {
        self.id = id
        self.trackID = trackID
        self.date = date
        self.laps = laps
        self.elapsedSeconds = elapsedSeconds
        self.lapStart = lapStart
        self.lapEnd = lapEnd
        self.source = source
        self.note = note
        self.createdAt = createdAt
        self.updatedAt = updatedAt
    }

    private enum CodingKeys: String, CodingKey {
        case id
        case trackID
        case date
        case laps
        case elapsedSeconds
        case lapStart
        case lapEnd
        case source
        case note
        case createdAt
        case updatedAt
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(UUID.self, forKey: .id)
        trackID = try container.decodeIfPresent(String.self, forKey: .trackID) ?? TrackCatalog.defaultTrackID
        date = try container.decode(Date.self, forKey: .date)
        laps = try container.decode(Double.self, forKey: .laps)
        elapsedSeconds = try container.decodeIfPresent(Double.self, forKey: .elapsedSeconds)
        lapStart = try container.decodeIfPresent(Date.self, forKey: .lapStart)
        lapEnd = try container.decodeIfPresent(Date.self, forKey: .lapEnd)
        source = try container.decodeIfPresent(String.self, forKey: .source)
        note = try container.decodeIfPresent(String.self, forKey: .note) ?? ""
        createdAt = try container.decodeIfPresent(Date.self, forKey: .createdAt) ?? date
        updatedAt = try container.decodeIfPresent(Date.self, forKey: .updatedAt) ?? createdAt
    }
}

public enum LoopMeasurement {
    public static let defaultTrack = TrackCatalog.defaultTrack
    public static let sourceDescription = defaultTrack.sourceDescription
    public static let lapLengthMeters = defaultTrack.lapLengthMeters
    public static let lapElevationGainMeters = defaultTrack.lapElevationGainMeters
    public static let lapElevationLossMeters = defaultTrack.lapElevationLossMeters
    public static let metersPerMile = DistanceUnits.metersPerMile
    public static let metersPerFoot = DistanceUnits.metersPerFoot
    public static let milestones = defaultTrack.milestones

    public static func distanceMeters(forLaps laps: Double) -> Double {
        defaultTrack.distanceMeters(forLaps: laps)
    }

    public static func distanceKilometers(forLaps laps: Double) -> Double {
        defaultTrack.distanceKilometers(forLaps: laps)
    }

    public static func distanceMiles(forLaps laps: Double) -> Double {
        defaultTrack.distanceMiles(forLaps: laps)
    }

    public static func distanceFeet(forLaps laps: Double) -> Double {
        defaultTrack.distanceFeet(forLaps: laps)
    }

    public static func elevationGainMeters(forLaps laps: Double) -> Double {
        defaultTrack.elevationGainMeters(forLaps: laps)
    }

    public static func elevationGainFeet(forLaps laps: Double) -> Double {
        defaultTrack.elevationGainFeet(forLaps: laps)
    }

    public static func paceSecondsPerMile(laps: Double, elapsedSeconds: Double?) -> Double? {
        defaultTrack.paceSecondsPerMile(laps: laps, elapsedSeconds: elapsedSeconds)
    }

    public static func highestMilestone(forMeters meters: Double) -> Milestone? {
        defaultTrack.highestMilestone(forMeters: meters)
    }

    public static func lapsString(_ laps: Double) -> String {
        if abs(laps - round(laps)) < 0.000_001 {
            return String(format: "%.0f", laps)
        }
        return String(format: "%.2f", laps)
    }
}
