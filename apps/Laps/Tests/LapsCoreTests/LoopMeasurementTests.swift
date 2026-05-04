import Testing
import Foundation
@testable import LapsCore

@Test func fifteenLapsExceedsFiveK() {
    let meters = LoopMeasurement.distanceMeters(forLaps: 15)
    #expect(abs(meters - 5_037.877528233683) < 0.000_001)
    #expect(LoopMeasurement.highestMilestone(forMeters: meters)?.id == "five_k")
}

@Test func milestoneLapThresholdsUseOneMeterOffsetMeasurement() {
    let thresholds = LoopMeasurement.milestones.map(\.firstWholeLapAtOrOver)
    #expect(thresholds == [15, 30, 63, 126])
}

@Test func defaultTrackCarriesAcceptedGreenwayMeasurement() {
    let track = TrackCatalog.defaultTrack
    #expect(track.id == "albany_greenway_1m")
    #expect(track.name == "Albany Greenway")
    #expect(abs(track.lapLengthMeters - LoopMeasurement.lapLengthMeters) < 0.000_001)
    #expect(abs(track.lapElevationGainMeters - 2.6834690714556757) < 0.000_001)
    #expect(abs(track.elevationGainFeet(forLaps: 38) - 334.5532306932929) < 0.000_001)
    #expect(track.thumbnailResourceName == "albany-greenway-1m")
    #expect(track.iconPoints.count > 20)
}

@Test func standardTrackLanesUseWorldAthleticsStaggers() {
    let expectedLengths = [
        "standard_track_lane_1": 400.000,
        "standard_track_lane_2": 407.038,
        "standard_track_lane_3": 414.704,
        "standard_track_lane_4": 422.370,
        "standard_track_lane_5": 430.034,
        "standard_track_lane_6": 437.700
    ]
    #expect(TrackCatalog.tracks.count == 7)
    for (trackID, expectedLength) in expectedLengths {
        let track = TrackCatalog.track(for: trackID)
        #expect(track != nil)
        #expect(abs((track?.lapLengthMeters ?? 0) - expectedLength) < 0.000_001)
        #expect(track?.lapElevationGainMeters == 0)
        #expect(track?.elevationSourceDescription == "Assumed flat")
        #expect((track?.iconPoints.count ?? 0) > 20)
    }
}

@Test func marathonExactLapsMatchesDiagnostics() {
    let marathon = LoopMeasurement.milestones.first { $0.id == "marathon" }
    #expect(marathon != nil)
    #expect(abs((marathon?.exactLaps ?? 0) - 125.63326449539716) < 0.000_001)
}

@Test func existingRunLogEntriesDecodeWithoutElapsedTime() throws {
    let data = Data(
        """
        [{
          "createdAt": "2026-05-03T12:39:56Z",
          "date": "2026-05-02T12:39:22Z",
          "id": "8B580D0D-8225-46E4-8BF8-C448E73295F7",
          "laps": 38,
          "note": "",
          "updatedAt": "2026-05-03T12:39:56Z"
        }]
        """.utf8
    )
    let decoder = JSONDecoder()
    decoder.dateDecodingStrategy = .iso8601
    let entries = try decoder.decode([RunEntry].self, from: data)
    #expect(entries.first?.laps == 38)
    #expect(entries.first?.trackID == TrackCatalog.defaultTrackID)
    #expect(entries.first?.elapsedSeconds == nil)
}
