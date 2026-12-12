package cn.qingheng.app

import org.junit.Assert.*
import org.junit.Test

class UpdatePolicyTest {
    private val apk = ReleaseApk("qingheng-0.1.18.apk", "https://whalestuff.site/qingheng/releases/0.1.18/qingheng-0.1.18.apk", 12345, "sha256:" + "ab".repeat(32))
    @Test fun serverSourceUsesPublicManifestAndVersionedApk() {
        assertEquals("https://whalestuff.site/qingheng/releases/latest.json", UpdateSource.MANIFEST)
        assertTrue(UpdateSource.ownsAsset(apk.url))
        assertFalse(UpdateSource.ownsAsset("https://github.com/yuhang-wang-xjtu/diet/releases/download/v0.1.18/qingheng-0.1.18.apk"))
    }
    @Test fun numericVersionsAvoidLexicographicOrderingAndPadMissingParts() {
        assertTrue(UpdatePolicy.compareVersions("v1.10.0", "1.9")!! > 0)
        assertEquals(0, UpdatePolicy.compareVersions("v1.7.0", "1.7"))
        assertTrue(UpdatePolicy.compareVersions("1.6", "1.7")!! < 0)
        assertTrue(UpdatePolicy.compareVersions("V2", "1.99.99")!! > 0)
    }
    @Test fun unknownOrPrereleaseVersionIsNotSilentlyInstalled() {
        for (v in listOf("latest", "v1.8-beta", "", "9999999999999.0", "1.2.3.4.5")) assertNull(UpdatePolicy.compareVersions(v, "1.7"))
        assertNull(UpdatePolicy.compareVersions("1.8", "unknown"))
    }
    @Test fun assetMustBelongToOfficialServerOverHttps() {
        assertTrue(UpdatePolicy.validAsset(apk))
        for (url in listOf(
            apk.url.replace("https:", "http:"),
            apk.url.replace("whalestuff.site", "whalestuff.site.evil.com"),
            apk.url.replace("/releases/0.1.18/", "/releases/0.1.17/"),
            apk.url.replace("/releases/", "/releases/../private/"),
            apk.url.replace("/releases/", "/releases/%2e%2e/"),
            apk.url + "?redirect=evil", apk.url + "#fragment",
            apk.url.replace("whalestuff.site", "user@whalestuff.site"),
            apk.url.replace("whalestuff.site", "whalestuff.site:8443")
        )) assertFalse(url, UpdatePolicy.validAsset(apk.copy(url = url)))
    }
    @Test fun metadataRejectsOversizedEmptyOrNonApkAttachments() {
        assertFalse(UpdatePolicy.validAsset(apk.copy(size = 0)))
        assertFalse(UpdatePolicy.validAsset(apk.copy(size = UpdatePolicy.MAX_APK + 1)))
        assertFalse(UpdatePolicy.validAsset(apk.copy(name = "source.zip")))
        assertFalse(UpdatePolicy.validAsset(apk.copy(url = apk.url.replace(".apk", ".zip"))))
    }
    @Test fun digestMustBeCompleteSha256() {
        assertTrue(UpdatePolicy.validAsset(apk.copy(digest = "sha256:" + "ab".repeat(32))))
        assertFalse(UpdatePolicy.validAsset(apk.copy(digest = "")))
        assertFalse(UpdatePolicy.validAsset(apk.copy(digest = "sha256:abc")))
        assertFalse(UpdatePolicy.validAsset(apk.copy(digest = "md5:" + "ab".repeat(16))))
    }
    private fun problem(pkg: String = "cn.qingheng.app", code: Long = 9, min: Int = 26, signers: Set<String> = setOf("A")) =
        UpdatePolicy.packageProblem(pkg, "cn.qingheng.app", code, 8, min, 33, signers, setOf("A"))
    @Test fun onlySameAppSignedUpgradeCanProceed() { assertNull(problem()) }
    @Test fun rejectsDifferentPackageEvenWhenSignatureMatches() { assertNotNull(problem(pkg = "other.app")) }
    @Test fun rejectsDowngradeAndReusedVersionCode() { assertNotNull(problem(code = 7)); assertNotNull(problem(code = 8)) }
    @Test fun rejectsUnsupportedAndroidAndMissingOrDifferentSignatures() {
        assertNotNull(problem(min = 34))
        assertNotNull(problem(signers = emptySet()))
        assertNotNull(problem(signers = setOf("B")))
        assertNotNull(problem(signers = setOf("A", "B")))
    }
}
