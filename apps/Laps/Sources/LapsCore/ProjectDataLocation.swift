import Foundation

public enum ProjectDataLocation {
    public static let runsFilePath = "/Users/miyawaki/Documents/Projects/0001/data/app/greenway-lap-log/runs.json"

    public static var runsFileURL: URL {
        URL(fileURLWithPath: runsFilePath)
    }
}
