from perception import agreement as A


def test_second_reading_that_shows_the_value_agrees():
    assert A.second_reading("8357", "Tuition fee 8357", "NOTICE Tuition fee 8357 Lab fee 1264")[0]


def test_second_reading_with_another_number_disagrees():
    same, seen = A.second_reading("6357", "Tuition fee 6357", "NOTICE Tuition fee 8357 Lab fee 1264")
    assert not same and "8357" in seen


def test_blur_and_noise_lower_the_score_and_clean_does_not():
    assert A.quality_factor({"blur_laplacian_var": 26.0, "noise": 2.0}) == (1.0, "")
    assert A.quality_factor({"blur_laplacian_var": 0.3, "noise": 0.3})[0] == 0.8
    assert "noisy" in A.quality_factor({"blur_laplacian_var": 900.0, "noise": 13.0})[1]
